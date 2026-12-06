"""Pure-Python worthiness, regret-window, and role threshold rules.

This module MUST stay 100% free of Django imports so every calculation is
deterministic, portable, fast, and verifiable in isolation.
"""

from __future__ import annotations

from calendar import monthrange
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

_TWO_PLACES = Decimal("0.01")


@dataclass(frozen=True)
class EngineThresholds:
    """Configurable thresholds and guardrails for the worthiness engine."""

    utilization_cap: float = 1.5
    min_data_points: int = 3
    alert_days: tuple[int, ...] = (30, 14, 7, 1)
    default_renewal_threshold: float = 0.40
    student_renewal_threshold: float = 0.50
    business_renewal_threshold: float = 0.40


@dataclass(frozen=True)
class CycleProgress:
    """Day position within a recurring commitment's current tracking window."""

    cycle_day: int
    cycle_length: int
    progress_ratio: float


@dataclass(frozen=True)
class CycleWindow:
    """Concrete billing period bounds resolved from cycle start and cycle length."""

    start_date: date
    end_date: date
    cycle_day: int
    cycle_length: int
    duration_months: float


@dataclass(frozen=True)
class RoleConfig:
    """Role-specific threshold and tone settings (never alters core math)."""

    role: str
    renewal_utilization_threshold: float
    strict_budget_sensitivity: bool
    suggest_cheaper_or_student_plan: bool
    separate_personal_business: bool
    no_tax_advice: bool
    tone_note: str


@dataclass(frozen=True)
class OptimismResult:
    """Optimism multiplier summary with minimum-data protection."""

    multiplier: float | None
    data_points: int
    min_data_points: int
    is_ready: bool
    status_label: str
    summary_text: str


@dataclass(frozen=True)
class RegretWindowAlert:
    """Active cancel/renewal window warning for a tracked commitment."""

    days_left: int
    checkpoint_days: int
    urgency: str
    utilization: float | None
    utilization_percent: int | None
    is_below_threshold: bool
    headline: str
    detail: str


def _to_decimal(value: Decimal | int | float) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def compute_utilization(
    actual_uses: int | float,
    promised_uses: int | float | None,
    cap: float = 1.5,
) -> float | None:
    """Compute promised-vs-actual utilization capped at ``cap`` (default 1.5).

    Returns ``None`` when no positive monthly promise has been set yet.
    """
    if cap <= 0:
        raise ValueError("utilization cap must be positive")
    if promised_uses is None or promised_uses <= 0:
        return None
    safe_actual = max(0.0, float(actual_uses))
    return min(safe_actual / float(promised_uses), float(cap))


def compute_cost_per_use(
    price_per_cycle: Decimal | int | float,
    actual_uses: int,
) -> Decimal:
    """Compute cost per real use via ``price / max(actual_uses, 1)``."""
    price = _to_decimal(price_per_cycle)
    if price < Decimal("0"):
        raise ValueError("price_per_cycle cannot be negative")
    divisor = Decimal(max(int(actual_uses), 1))
    return (price / divisor).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def compute_cycle_progress(
    billing_cycle: str,
    today: date,
    *,
    cycle_start: date | None = None,
    next_due: date | None = None,
    created_date: date | None = None,
) -> CycleProgress | None:
    """Return elapsed day (1..cycle_length) within the current tracking window."""
    cycle = billing_cycle.strip().lower()
    if cycle == "one_time":
        return None
    cycle_length = 7 if cycle == "weekly" else 30

    if cycle_start is not None:
        if today < cycle_start:
            cycle_day = 1
        else:
            cycle_day = ((today - cycle_start).days % cycle_length) + 1
    elif next_due is not None and 0 <= (next_due - today).days <= cycle_length:
        days_until_due = (next_due - today).days
        cycle_day = max(1, min(cycle_length, cycle_length - days_until_due))
    elif created_date is not None:
        if today < created_date:
            cycle_day = 1
        else:
            cycle_day = ((today - created_date).days % cycle_length) + 1
    else:
        cycle_day = cycle_length

    return CycleProgress(
        cycle_day=cycle_day,
        cycle_length=cycle_length,
        progress_ratio=round(cycle_day / cycle_length, 4),
    )


def _add_months(anchor: date, months: int) -> date:
    total_months = (anchor.year * 12 + (anchor.month - 1)) + months
    year, month_zero = divmod(total_months, 12)
    month = month_zero + 1
    last_day = monthrange(year, month)[1]
    return date(year, month, min(anchor.day, last_day))


def _step_cycle_date(anchor: date, cycle: str, steps: int) -> date:
    if cycle == "weekly":
        return anchor + timedelta(days=7 * steps)
    months_per_step = {
        "monthly": 1,
        "quarterly": 3,
        "half_yearly": 6,
        "yearly": 12,
    }.get(cycle, 1)
    return _add_months(anchor, months_per_step * steps)


def compute_cycle_window(
    billing_cycle: str,
    ref_day: date,
    *,
    cycle_start: date | None = None,
    next_due: date | None = None,
    created_date: date | None = None,
) -> CycleWindow | None:
    """Resolve active billing period bounds ``[start_date, end_date]`` around ``ref_day``."""
    cycle = billing_cycle.strip().lower()
    if cycle == "one_time":
        return None

    months_map = {
        "weekly": round(7 / 30.0, 4),
        "monthly": 1.0,
        "quarterly": 3.0,
        "half_yearly": 6.0,
        "yearly": 12.0,
    }
    if cycle not in months_map:
        raise ValueError(f"Unsupported billing cycle: {billing_cycle}")

    if cycle_start is not None:
        anchor = cycle_start
    elif next_due is not None:
        anchor = _step_cycle_date(next_due, cycle, -1)
    elif created_date is not None:
        anchor = created_date
    else:
        anchor = ref_day.replace(day=1)

    step_idx = 0
    window_start = anchor
    if ref_day >= anchor:
        while True:
            candidate = _step_cycle_date(anchor, cycle, step_idx + 1)
            if candidate > ref_day:
                break
            step_idx += 1
            window_start = candidate
    else:
        while window_start > ref_day:
            step_idx -= 1
            window_start = _step_cycle_date(anchor, cycle, step_idx)

    next_start = _step_cycle_date(anchor, cycle, step_idx + 1)
    window_end = next_start - timedelta(days=1)
    cycle_length = max(1, (window_end - window_start).days + 1)
    cycle_day = max(1, min(cycle_length, (ref_day - window_start).days + 1))

    return CycleWindow(
        start_date=window_start,
        end_date=window_end,
        cycle_day=cycle_day,
        cycle_length=cycle_length,
        duration_months=months_map[cycle],
    )


def scale_promised_for_cycle(
    promised_uses_per_month: int | None,
    billing_cycle: str,
) -> int | None:
    """Scale a monthly usage goal proportionally to a commitment's full billing cycle duration."""
    if promised_uses_per_month is None or promised_uses_per_month <= 0:
        return None
    cycle = billing_cycle.strip().lower()
    if cycle == "weekly":
        return max(1, round(promised_uses_per_month * 7 / 30))
    multipliers = {
        "monthly": 1,
        "quarterly": 3,
        "half_yearly": 6,
        "yearly": 12,
        "one_time": 1,
    }
    return promised_uses_per_month * multipliers.get(cycle, 1)


def prorate_calendar_month_target(
    promised_uses_per_month: int | None,
    month_start: date,
    month_end: date,
    *,
    cycle_start: date | None,
) -> int | None:
    """Adjust monthly goal for the remaining active days when a cycle starts mid-month."""
    if promised_uses_per_month is None or promised_uses_per_month <= 0:
        return None
    if cycle_start is not None and month_start < cycle_start <= month_end:
        total_days = max(1, (month_end - month_start).days + 1)
        active_days = max(1, (month_end - cycle_start).days + 1)
        return max(1, round(promised_uses_per_month * active_days / total_days))
    return promised_uses_per_month


def compute_paced_utilization(
    actual_uses: int | float,
    promised_uses: int | float | None,
    *,
    cycle_day: int | None = None,
    cycle_length: int | None = None,
    cap: float = 1.5,
) -> float | None:
    """Compare actual uses against expected uses by ``cycle_day`` of the current cycle."""
    if cap <= 0:
        raise ValueError("utilization cap must be positive")
    if promised_uses is None or promised_uses <= 0:
        return None
    if cycle_day is None or cycle_length is None or cycle_length <= 0:
        return compute_utilization(actual_uses, promised_uses, cap=cap)

    safe_day = max(1, min(int(cycle_day), int(cycle_length)))
    expected_to_date = float(promised_uses) * (safe_day / float(cycle_length))
    safe_actual = max(0.0, float(actual_uses))

    if expected_to_date < 1.0 and safe_actual == 0.0:
        return None

    effective_expected = max(1.0, expected_to_date)
    return min(safe_actual / effective_expected, float(cap))


def compute_paced_cost_per_use(
    price_per_cycle: Decimal | int | float,
    actual_uses: int,
    *,
    cycle_day: int | None = None,
    cycle_length: int | None = None,
) -> Decimal:
    """Project full-cycle cost per use from current pace (with a 3-day early floor)."""
    price = _to_decimal(price_per_cycle)
    if price < Decimal("0"):
        raise ValueError("price_per_cycle cannot be negative")
    if actual_uses <= 0 or cycle_day is None or cycle_length is None or cycle_length <= 0:
        return compute_cost_per_use(price, actual_uses)

    safe_day = max(1, min(int(cycle_day), int(cycle_length)))
    effective_day = max(safe_day, min(3, int(cycle_length)))
    projected_uses = max(
        float(actual_uses),
        float(actual_uses) * (float(cycle_length) / float(effective_day)),
    )
    return (price / Decimal(str(round(projected_uses, 4)))).quantize(
        _TWO_PLACES, rounding=ROUND_HALF_UP
    )


def normalize_monthly_cost(
    amount: Decimal | int | float,
    billing_cycle: str,
) -> Decimal:
    """Convert a commitment's cycle amount into an approximate monthly equivalent."""
    price = _to_decimal(amount)
    if price < Decimal("0"):
        raise ValueError("amount cannot be negative")
    cycle = billing_cycle.strip().lower()
    if cycle == "weekly":
        monthly = (price * Decimal("52")) / Decimal("12")
    elif cycle == "monthly":
        monthly = price
    elif cycle == "quarterly":
        monthly = price / Decimal("3")
    elif cycle == "half_yearly":
        monthly = price / Decimal("6")
    elif cycle == "yearly":
        monthly = price / Decimal("12")
    elif cycle == "one_time":
        monthly = Decimal("0.00")
    else:
        raise ValueError(f"Unsupported billing cycle: {billing_cycle}")
    return monthly.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def has_sufficient_pattern_data(
    data_points: int | Sequence[object],
    minimum: int = 3,
) -> bool:
    """Return True only when at least ``minimum`` real data points exist."""
    if minimum < 1:
        raise ValueError("minimum data points must be at least 1")
    if isinstance(data_points, bool):
        raise TypeError("data_points must be an int count or sequence, not bool")
    count = data_points if isinstance(data_points, int) else len(data_points)
    return count >= minimum


def compute_optimism_multiplier(
    past_ratios: Sequence[float | None],
    min_data_points: int = 3,
) -> OptimismResult:
    """Compute average ``actual / promised`` ratio once ``min_data_points`` exist."""
    if min_data_points < 1:
        raise ValueError("min_data_points must be at least 1")

    valid_ratios = [max(0.0, float(r)) for r in past_ratios if r is not None]
    count = len(valid_ratios)

    if not has_sufficient_pattern_data(count, minimum=min_data_points):
        remaining = min_data_points - count
        noun = "item" if remaining == 1 else "items"
        return OptimismResult(
            multiplier=None,
            data_points=count,
            min_data_points=min_data_points,
            is_ready=False,
            status_label="Too early to tell",
            summary_text=(
                f"Track {remaining} more {noun} with a monthly goal before "
                "we spot a promise-vs-reality pattern."
            ),
        )

    multiplier = round(sum(valid_ratios) / count, 2)
    pct = round(multiplier * 100)
    if multiplier >= 1.0:
        label = "Right on or ahead of plan"
        summary = f"Across {count} tracked items, real usage averages {pct}% of what you planned."
    elif multiplier >= 0.65:
        label = "Close to your plan"
        summary = (
            f"Across {count} tracked items, real usage averages {pct}% of your "
            "plan — steady and grounded."
        )
    else:
        label = "Goals tend to run optimistic"
        summary = (
            f"Across {count} tracked items, real usage averages {pct}% of your "
            "plan. Trying a smaller goal next time can feel lighter."
        )

    return OptimismResult(
        multiplier=multiplier,
        data_points=count,
        min_data_points=min_data_points,
        is_ready=True,
        status_label=label,
        summary_text=summary,
    )


def evaluate_regret_window(
    cancel_deadline: date | None,
    today: date,
    utilization: float | None,
    *,
    alert_days: Sequence[int] = (30, 14, 7, 1),
    renewal_threshold: float = 0.40,
    cycle_day_label: str | None = None,
) -> RegretWindowAlert | None:
    """Evaluate whether a commitment is inside a regret-window checkpoint."""
    if cancel_deadline is None:
        return None

    checkpoints = sorted({int(day) for day in alert_days if int(day) >= 0})
    if not checkpoints:
        return None

    days_left = (cancel_deadline - today).days
    max_window = checkpoints[-1]
    if days_left < 0 or days_left > max_window:
        return None

    matched_checkpoint = next((cp for cp in checkpoints if days_left <= cp), max_window)
    if days_left <= 1:
        urgency = "critical"
    elif days_left <= 7:
        urgency = "urgent"
    elif days_left <= 14:
        urgency = "soon"
    else:
        urgency = "heads_up"

    util_pct = round(utilization * 100) if utilization is not None else None
    is_below = utilization is not None and utilization < renewal_threshold

    if days_left == 0:
        headline = "Last day to decide before renewal"
    elif days_left == 1:
        headline = "1 day left in your cancel window"
    else:
        headline = f"{days_left} days left in your cancel window"

    if util_pct is None:
        detail = "No monthly goal set yet — take a calm look before deciding."
    elif cycle_day_label:
        if is_below:
            detail = (
                f"On {cycle_day_label}, pace is {util_pct}% of your plan, below "
                f"your {round(renewal_threshold * 100)}% review mark."
            )
        else:
            detail = f"On {cycle_day_label}, pace is {util_pct}% of your plan so far."
    elif is_below:
        detail = (
            f"You have used {util_pct}% of your monthly plan, which is below "
            f"your {round(renewal_threshold * 100)}% review mark."
        )
    else:
        detail = f"You have used {util_pct}% of your monthly plan so far."

    return RegretWindowAlert(
        days_left=days_left,
        checkpoint_days=matched_checkpoint,
        urgency=urgency,
        utilization=utilization,
        utilization_percent=util_pct,
        is_below_threshold=is_below,
        headline=headline,
        detail=detail,
    )


def get_role_config(
    role: str | None,
    *,
    thresholds: EngineThresholds | None = None,
    overrides: Mapping[str, RoleConfig] | None = None,
) -> RoleConfig:
    """Return configurable thresholds and tone settings for a user role."""
    cfg = thresholds or EngineThresholds()
    normalized = (role or "other").strip().lower()

    if overrides and normalized in overrides:
        return overrides[normalized]

    defaults: dict[str, RoleConfig] = {
        "student": RoleConfig(
            role="student",
            renewal_utilization_threshold=cfg.student_renewal_threshold,
            strict_budget_sensitivity=True,
            suggest_cheaper_or_student_plan=True,
            separate_personal_business=False,
            no_tax_advice=False,
            tone_note=(
                "Student budget view: items under 50% use get an earlier "
                "heads-up and a nudge to check student or lighter plans."
            ),
        ),
        "employee": RoleConfig(
            role="employee",
            renewal_utilization_threshold=cfg.default_renewal_threshold,
            strict_budget_sensitivity=False,
            suggest_cheaper_or_student_plan=False,
            separate_personal_business=False,
            no_tax_advice=False,
            tone_note=(
                "Balanced 40% threshold: keeps steady workhorse subscriptions "
                "quiet while flagging unused ones."
            ),
        ),
        "business": RoleConfig(
            role="business",
            renewal_utilization_threshold=cfg.business_renewal_threshold,
            strict_budget_sensitivity=False,
            suggest_cheaper_or_student_plan=False,
            separate_personal_business=True,
            no_tax_advice=True,
            tone_note=(
                "Business owner view: Personal and Business commitments stay "
                "separate. Usage tracking only — not tax or financial advice."
            ),
        ),
        "other": RoleConfig(
            role="other",
            renewal_utilization_threshold=cfg.default_renewal_threshold,
            strict_budget_sensitivity=False,
            suggest_cheaper_or_student_plan=False,
            separate_personal_business=False,
            no_tax_advice=False,
            tone_note=(
                "Calm 40% threshold to spotlight memberships and subscriptions you rarely touch."
            ),
        ),
    }
    return defaults.get(normalized, defaults["other"])
