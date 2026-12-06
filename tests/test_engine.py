"""Unit tests for the pure-Python worthiness rules engine."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from engine import (
    EngineThresholds,
    RoleConfig,
    compute_cost_per_use,
    compute_cycle_progress,
    compute_cycle_window,
    compute_optimism_multiplier,
    compute_paced_cost_per_use,
    compute_paced_utilization,
    compute_utilization,
    compute_worth_score,
    evaluate_regret_window,
    get_role_config,
    has_sufficient_pattern_data,
    normalize_monthly_cost,
    prorate_calendar_month_target,
    scale_promised_for_cycle,
)


def test_compute_utilization_caps_and_handles_missing_promises() -> None:
    """Utilization divides actual by promised, caps at 1.5, and returns None when unset."""
    assert compute_utilization(9, 12) == pytest.approx(0.75)
    assert compute_utilization(0, 10) == 0.0
    assert compute_utilization(-3, 10) == 0.0
    assert compute_utilization(24, 12) == 1.5
    assert compute_utilization(24, 12, cap=2.0) == 2.0
    assert compute_utilization(5, None) is None
    assert compute_utilization(5, 0) is None
    assert compute_utilization(5, -2) is None

    with pytest.raises(ValueError):
        compute_utilization(5, 10, cap=0)


def test_compute_cost_per_use_avoids_zero_division_and_rounds_half_up() -> None:
    """Cost per use falls back to divisor 1 on zero uses and rounds to 2 decimals."""
    assert compute_cost_per_use(Decimal("1200.00"), 0) == Decimal("1200.00")
    assert compute_cost_per_use(Decimal("1200.00"), 1) == Decimal("1200.00")
    assert compute_cost_per_use(Decimal("1200.00"), 8) == Decimal("150.00")
    assert compute_cost_per_use(Decimal("499.00"), 3) == Decimal("166.33")
    assert compute_cost_per_use("10.01", 2) == Decimal("5.01")

    with pytest.raises(ValueError):
        compute_cost_per_use(Decimal("-1.00"), 2)


def test_normalize_monthly_cost_across_cycles() -> None:
    """Billing cycle amounts convert predictably into monthly costs."""
    assert normalize_monthly_cost(Decimal("499.00"), "monthly") == Decimal("499.00")
    assert normalize_monthly_cost(Decimal("1200.00"), "yearly") == Decimal("100.00")
    assert normalize_monthly_cost(Decimal("300.00"), "quarterly") == Decimal("100.00")
    assert normalize_monthly_cost(Decimal("100.00"), "weekly") == Decimal("433.33")
    assert normalize_monthly_cost(Decimal("2500.00"), "one_time") == Decimal("0.00")

    with pytest.raises(ValueError):
        normalize_monthly_cost(Decimal("100.00"), "daily")


def test_has_sufficient_pattern_data_enforces_minimum_three() -> None:
    """Pattern detection never fires with fewer than three data points."""
    assert has_sufficient_pattern_data(0) is False
    assert has_sufficient_pattern_data(2) is False
    assert has_sufficient_pattern_data(3) is True
    assert has_sufficient_pattern_data([0.5, 0.8]) is False
    assert has_sufficient_pattern_data([0.5, 0.8, 1.0]) is True
    assert has_sufficient_pattern_data(2, minimum=2) is True

    with pytest.raises(TypeError):
        has_sufficient_pattern_data(True)


def test_compute_optimism_multiplier_requires_three_data_points() -> None:
    """Fewer than 3 data points must report 'Too early to tell'."""
    too_early_two = compute_optimism_multiplier([0.5, 0.8])
    assert too_early_two.is_ready is False
    assert too_early_two.multiplier is None
    assert too_early_two.data_points == 2
    assert "too early to tell" in too_early_two.status_label.lower()

    with_nulls = compute_optimism_multiplier([0.5, None, 0.9, None])
    assert with_nulls.is_ready is False
    assert with_nulls.data_points == 2

    optimistic = compute_optimism_multiplier([0.25, 0.5, 0.45])
    assert optimistic.is_ready is True
    assert optimistic.multiplier == 0.4
    assert optimistic.data_points == 3

    ahead = compute_optimism_multiplier([1.0, 1.2, 1.1])
    assert ahead.is_ready is True
    assert ahead.multiplier == 1.1
    assert "ahead" in ahead.status_label.lower()

    custom_min = compute_optimism_multiplier([0.5, 0.7], min_data_points=2)
    assert custom_min.is_ready is True
    assert custom_min.multiplier == 0.6


@pytest.mark.parametrize(
    ("days_offset", "expected_checkpoint", "expected_urgency"),
    [
        (30, 30, "heads_up"),
        (14, 14, "soon"),
        (7, 7, "urgent"),
        (1, 1, "critical"),
        (0, 1, "critical"),
    ],
)
def test_evaluate_regret_window_checkpoints(
    days_offset: int,
    expected_checkpoint: int,
    expected_urgency: str,
) -> None:
    """Regret windows match exact 30, 14, 7, 1 day thresholds cleanly."""
    today = date(2026, 6, 1)
    deadline = today + timedelta(days=days_offset)
    alert = evaluate_regret_window(deadline, today, 0.25, renewal_threshold=0.40)

    assert alert is not None
    assert alert.days_left == days_offset
    assert alert.checkpoint_days == expected_checkpoint
    assert alert.urgency == expected_urgency
    assert alert.utilization_percent == 25
    assert alert.is_below_threshold is True


def test_evaluate_regret_window_ignores_expired_and_distant_deadlines() -> None:
    """Deadlines outside [0, max(alert_days)] or None return no alert."""
    today = date(2026, 6, 1)
    assert evaluate_regret_window(None, today, 0.2) is None
    assert evaluate_regret_window(today - timedelta(days=1), today, 0.2) is None
    assert evaluate_regret_window(today + timedelta(days=31), today, 0.2) is None

    custom_alert = evaluate_regret_window(
        today + timedelta(days=10),
        today,
        None,
        alert_days=(10, 3),
    )
    assert custom_alert is not None
    assert custom_alert.checkpoint_days == 10
    assert custom_alert.utilization_percent is None
    assert custom_alert.is_below_threshold is False


def test_get_role_config_thresholds_and_configurable_overrides() -> None:
    """Roles change review thresholds and UI tone notes without altering math."""
    student = get_role_config("student")
    employee = get_role_config("employee")
    business = get_role_config("business")
    other = get_role_config("unknown-role")

    assert student.renewal_utilization_threshold == 0.50
    assert student.strict_budget_sensitivity is True
    assert student.suggest_cheaper_or_student_plan is True

    assert employee.renewal_utilization_threshold == 0.40
    assert employee.strict_budget_sensitivity is False

    assert business.renewal_utilization_threshold == 0.40
    assert business.separate_personal_business is True
    assert business.no_tax_advice is True

    assert other.role == "other"
    assert other.renewal_utilization_threshold == 0.40

    custom_thresholds = EngineThresholds(
        student_renewal_threshold=0.60,
        default_renewal_threshold=0.45,
    )
    assert (
        get_role_config("student", thresholds=custom_thresholds).renewal_utilization_threshold
        == 0.60
    )
    assert (
        get_role_config("employee", thresholds=custom_thresholds).renewal_utilization_threshold
        == 0.45
    )

    override = RoleConfig(
        role="student",
        renewal_utilization_threshold=0.55,
        strict_budget_sensitivity=True,
        suggest_cheaper_or_student_plan=False,
        separate_personal_business=False,
        no_tax_advice=False,
        tone_note="Custom student override.",
    )
    assert get_role_config("student", overrides={"student": override}) == override

    # Verify core math stays identical regardless of role.
    assert compute_utilization(4, 10) == 0.4
    assert compute_cost_per_use(Decimal("500.00"), 4) == Decimal("125.00")


def test_compute_cycle_progress_and_day_paced_scoring() -> None:
    """Day-paced utilization and projected cost per use score early vs mid-cycle fairly."""
    today = date(2026, 12, 5)

    # 1. cycle_start takes priority, wraps modulo cycle length, and falls back to next_due/created
    day5 = compute_cycle_progress("monthly", today, cycle_start=date(2026, 12, 1))
    assert day5 is not None
    assert (day5.cycle_day, day5.cycle_length) == (5, 30)

    wrapped = compute_cycle_progress("monthly", today, cycle_start=date(2026, 10, 1))
    assert wrapped is not None
    assert wrapped.cycle_day == 6

    from_due = compute_cycle_progress(
        "monthly",
        today,
        next_due=today + timedelta(days=25),
        created_date=today,
    )
    assert from_due is not None
    assert from_due.cycle_day == 5

    from_created = compute_cycle_progress("monthly", today, created_date=date(2026, 12, 1))
    assert from_created is not None
    assert from_created.cycle_day == 5

    weekly = compute_cycle_progress("weekly", today, cycle_start=date(2026, 12, 3))
    assert weekly is not None
    assert (weekly.cycle_day, weekly.cycle_length) == (3, 7)

    assert compute_cycle_progress("one_time", today, cycle_start=date(2026, 12, 1)) is None

    # 2. Same 4 logged uses on a 20/mo plan: Day 5 is ahead of pace; Day 15 is behind pace
    day5_pace = compute_paced_utilization(4, 20, cycle_day=5, cycle_length=30)
    day15_pace = compute_paced_utilization(4, 20, cycle_day=15, cycle_length=30)
    assert day5_pace == pytest.approx(1.2)
    assert day15_pace == pytest.approx(0.4)

    # Relative to promise: 4 uses on Day 15 with an 8/mo goal is right on 100% pace
    smaller_goal_pace = compute_paced_utilization(4, 8, cycle_day=15, cycle_length=30)
    assert smaller_goal_pace == pytest.approx(1.0)

    # Day 1 zero-use protection when less than 1 full use is expected so far
    assert compute_paced_utilization(0, 20, cycle_day=1, cycle_length=30) is None
    assert compute_paced_utilization(0, 30, cycle_day=1, cycle_length=30) == 0.0

    # 3. Projected cost per use uses 3-day floor and scales into worth scoring
    day1_cpu = compute_paced_cost_per_use(Decimal("1000.00"), 1, cycle_day=1, cycle_length=30)
    day5_cpu = compute_paced_cost_per_use(Decimal("1000.00"), 4, cycle_day=5, cycle_length=30)
    day15_cpu = compute_paced_cost_per_use(Decimal("1000.00"), 4, cycle_day=15, cycle_length=30)
    assert day1_cpu == Decimal("100.00")
    assert day5_cpu == Decimal("41.67")
    assert day15_cpu == Decimal("125.00")

    day5_worth = compute_worth_score(day5_pace, day5_cpu, actual_uses=4)
    day15_worth = compute_worth_score(day15_pace, day15_cpu, actual_uses=4)
    assert day5_worth.verdict == "worth_it"
    assert day5_worth.worth_score > day15_worth.worth_score


def test_half_yearly_cycle_windows_scaling_and_calendar_proration() -> None:
    """Billing cycle windows cross calendar boundaries accurately; half-yearly scales by 6."""
    assert normalize_monthly_cost(Decimal("6000.00"), "half_yearly") == Decimal("1000.00")
    assert scale_promised_for_cycle(4, "half_yearly") == 24
    assert scale_promised_for_cycle(12, "quarterly") == 36
    assert scale_promised_for_cycle(10, "monthly") == 10

    # Dec 7 with cycle_start Nov 15 -> Nov 15 .. Dec 14 active window (day 23 of 30)
    cross_month = compute_cycle_window("monthly", date(2026, 12, 7), cycle_start=date(2026, 11, 15))
    assert cross_month is not None
    assert (cross_month.start_date, cross_month.end_date) == (
        date(2026, 11, 15),
        date(2026, 12, 14),
    )
    assert (cross_month.cycle_day, cross_month.cycle_length) == (23, 30)

    # Dec 7 with Dec 6 cycle_start -> Dec 6 .. Jan 5 window (day 2 of 31)
    dec_anchor = compute_cycle_window("monthly", date(2026, 12, 7), cycle_start=date(2026, 12, 6))
    assert dec_anchor is not None
    assert (dec_anchor.start_date, dec_anchor.end_date) == (date(2026, 12, 6), date(2027, 1, 5))
    assert (dec_anchor.cycle_day, dec_anchor.cycle_length) == (2, 31)

    # Looking backward before Dec 6 steps cleanly into Nov 6 .. Dec 5
    prior_cycle = compute_cycle_window("monthly", date(2026, 11, 20), cycle_start=date(2026, 12, 6))
    assert prior_cycle is not None
    assert (prior_cycle.start_date, prior_cycle.end_date) == (date(2026, 11, 6), date(2026, 12, 5))

    # Half-yearly cycle spans 6 calendar months cleanly
    half_yr = compute_cycle_window("half_yearly", date(2026, 12, 7), cycle_start=date(2026, 7, 10))
    assert half_yr is not None
    assert (half_yr.start_date, half_yr.end_date) == (date(2026, 7, 10), date(2027, 1, 9))
    assert half_yr.duration_months == 6.0

    # Calendar month proration scales mid-month start down to achievable days
    assert (
        prorate_calendar_month_target(
            12, date(2026, 12, 1), date(2026, 12, 31), cycle_start=date(2026, 12, 6)
        )
        == 10
    )
    assert (
        prorate_calendar_month_target(
            12, date(2026, 12, 1), date(2026, 12, 31), cycle_start=date(2026, 11, 15)
        )
        == 12
    )
