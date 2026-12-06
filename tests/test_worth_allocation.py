"""Unit tests for Phase 4 pure-Python worth score, allocation, renewal, and buddy templates."""

from decimal import Decimal

import pytest

from engine import (
    AllocationInput,
    answer_template_question,
    build_template_buddy_note,
    compute_budget_allocation,
    compute_cost_per_use_score,
    compute_worth_score,
    get_role_config,
    recommend_renewal_action,
)


def test_cost_per_use_score_uses_history_or_labeled_generic_baseline() -> None:
    """Category history overrides currency generic baseline when present."""
    generic = compute_cost_per_use_score(Decimal("200.00"), currency="INR")
    assert generic.baseline_source == "generic_default"
    assert generic.baseline_cost == Decimal("200.00")
    assert generic.score == pytest.approx(0.5)

    usd_generic = compute_cost_per_use_score(Decimal("5.00"), currency="USD")
    assert usd_generic.baseline_source == "generic_default"
    assert usd_generic.baseline_cost == Decimal("5.00")
    assert usd_generic.score == pytest.approx(0.5)

    free = compute_cost_per_use_score(Decimal("0.00"), currency="INR")
    assert free.score == 1.0

    with_history = compute_cost_per_use_score(
        Decimal("150.00"),
        category_history_costs=[Decimal("100.00"), Decimal("150.00"), Decimal("300.00")],
        currency="INR",
    )
    assert with_history.baseline_source == "category_history"
    assert with_history.baseline_cost == Decimal("150.00")
    assert with_history.score == pytest.approx(0.5)


def test_worth_score_weights_default_rating_and_caps() -> None:
    """w = 0.5*min(u,1) + 0.3*cost_score + 0.2*rating, defaulting missing rating to 0.5."""
    res = compute_worth_score(
        utilization=1.5,
        cost_per_use=Decimal("200.00"),
        currency="INR",
        user_rating=None,
        actual_uses=12,
    )
    # min(1.5, 1.0)=1.0*0.5 + 0.5*0.3 + 0.5*0.2 = 0.75
    assert res.worth_score == 0.75
    assert res.rating_norm == 0.5
    assert res.verdict == "worth_it"
    assert res.verdict_label == "Worth it"
    assert res.verdict_tone == "good"

    regret = compute_worth_score(
        utilization=0.1,
        cost_per_use=Decimal("800.00"),
        currency="INR",
        user_rating=1,
        actual_uses=1,
    )
    assert regret.rating_norm == 0.0
    assert regret.verdict == "regret"

    unset = compute_worth_score(
        utilization=None,
        cost_per_use=Decimal("200.00"),
        currency="INR",
        actual_uses=0,
    )
    assert unset.utilization_component == 0.5
    assert unset.data_thin is True


def test_recommend_renewal_actions_cover_all_four_outcomes_and_roles() -> None:
    """Rules pick Renew, Downgrade, Pause, or Cancel cleanly with role thresholds."""
    employee = get_role_config("employee")
    student = get_role_config("student")

    renew = recommend_renewal_action(
        0.45,
        0.60,
        role_config=employee,
        days_to_deadline=5,
        monthly_cost=Decimal("500.00"),
        actual_uses=5,
        merchant="NoteApp",
    )
    assert renew.action == "renew"
    assert renew.money_impact_kind == "spent"

    # Identical usage of 45% triggers Downgrade under Student (50% threshold)
    stud_downgrade = recommend_renewal_action(
        0.45,
        0.60,
        role_config=student,
        days_to_deadline=5,
        monthly_cost=Decimal("500.00"),
        actual_uses=5,
        merchant="NoteApp",
    )
    assert stud_downgrade.action == "downgrade"
    assert stud_downgrade.money_impact_kind == "saved"
    assert "student" in stud_downgrade.reason.lower()

    pause = recommend_renewal_action(
        0.10,
        0.40,
        role_config=employee,
        days_to_deadline=12,
        monthly_cost=Decimal("1000.00"),
        actual_uses=1,
        merchant="Gym",
    )
    assert pause.action == "pause"

    cancel = recommend_renewal_action(
        0.0,
        0.15,
        role_config=employee,
        days_to_deadline=3,
        monthly_cost=Decimal("1200.00"),
        actual_uses=0,
        merchant="Cloud",
    )
    assert cancel.action == "cancel"
    assert "not financial advice" in cancel.disclaimer.lower()

    unset_urgent = recommend_renewal_action(
        None,
        0.50,
        role_config=employee,
        days_to_deadline=4,
        monthly_cost=Decimal("600.00"),
        actual_uses=0,
        merchant="Trial",
    )
    assert unset_urgent.action == "cancel"


def test_budget_allocation_caps_cost_and_stays_category_neutral() -> None:
    """Shares follow p*(0.5+w)/sum, cap at real cost, and treat categories identically."""
    fitness = AllocationInput(1, "Gym", "Fitness", Decimal("500.00"), 0.80, 5)
    streaming = AllocationInput(2, "Cinema", "Streaming", Decimal("500.00"), 0.80, 5)
    neutral = compute_budget_allocation([fitness, streaming], Decimal("2000.00"))
    assert len(neutral.items) == 2
    assert neutral.items[0].suggested_share == neutral.items[1].suggested_share == Decimal("500.00")
    assert neutral.items[0].was_capped_by_cost is True
    assert neutral.total_allocated == Decimal("1000.00")
    assert neutral.leftover == Decimal("1000.00")
    assert neutral.data_thin is True  # < 3 items

    empty = compute_budget_allocation([], Decimal("5000.00"))
    assert empty.total_allocated == Decimal("0.00")
    assert empty.leftover == Decimal("5000.00")

    zero_budget = compute_budget_allocation([fitness], Decimal("0.00"))
    assert zero_budget.items[0].suggested_share == Decimal("0.00")
    assert zero_budget.leftover_pct == 0.0


def test_template_buddy_notes_use_real_numbers_and_guardrails() -> None:
    """Template notes surface computed facts gently without financial advice."""
    employee = get_role_config("employee")
    worth = compute_worth_score(0.75, Decimal("133.33"), actual_uses=9)
    rec = recommend_renewal_action(
        0.75,
        worth.worth_score,
        role_config=employee,
        days_to_deadline=10,
        monthly_cost=Decimal("1200.00"),
        actual_uses=9,
        merchant="CityFit Gym",
    )
    note = build_template_buddy_note(
        merchant="CityFit Gym",
        actual_uses=9,
        promised_uses=12,
        utilization_pct=75,
        cost_per_use_formatted="₹133.33",
        amount_formatted="₹1,200",
        worth=worth,
        recommendation=rec,
        cancel_deadline_label="10 days left to cancel",
    )
    assert "9 of 12" in note.message
    assert "₹133.33" in note.message

    score_reply = answer_template_question(
        "how was this scored?",
        note=note,
        recommendation=rec,
        worth=worth,
        merchant="CityFit Gym",
    )
    assert str(worth.worth_score) in score_reply

    support = answer_template_question(
        "I feel overwhelmed about bills",
        note=note,
        recommendation=rec,
        worth=worth,
        merchant="CityFit Gym",
    )
    assert "someone you trust" in support.lower()


def test_budget_alignment_raises_budget_when_used_and_flags_regret_when_underused() -> None:
    """Over-budget items recommend Raise budget if actively used, or Cancel/Regret otherwise."""
    employee = get_role_config("employee")
    budget = Decimal("2000.00")
    expensive = Decimal("3000.00")

    used_worth = compute_worth_score(
        utilization=0.9,
        cost_per_use=Decimal("250.00"),
        actual_uses=10,
        role_config=employee,
        monthly_cost=expensive,
        monthly_budget=budget,
    )
    assert used_worth.verdict == "okay"
    assert used_worth.verdict_label == "Over budget"

    used_rec = recommend_renewal_action(
        0.9,
        used_worth.worth_score,
        role_config=employee,
        days_to_deadline=12,
        monthly_cost=expensive,
        actual_uses=10,
        merchant="Executive Club",
        monthly_budget=budget,
    )
    assert used_rec.action == "adjust_budget"
    assert used_rec.action_label == "Raise budget"
    assert used_rec.money_impact_kind == "budget"
    assert used_rec.money_impact_amount == Decimal("1000.00")

    unused_worth = compute_worth_score(
        utilization=0.1,
        cost_per_use=Decimal("3000.00"),
        actual_uses=1,
        role_config=employee,
        monthly_cost=expensive,
        monthly_budget=budget,
    )
    assert unused_worth.verdict == "regret"
    assert unused_worth.verdict_label == "Regret"
    assert unused_worth.worth_score <= 0.35

    unused_rec = recommend_renewal_action(
        0.1,
        unused_worth.worth_score,
        role_config=employee,
        days_to_deadline=12,
        monthly_cost=expensive,
        actual_uses=1,
        merchant="Executive Club",
        monthly_budget=budget,
    )
    assert unused_rec.action == "cancel"
    assert unused_rec.action_label == "Cancel"
    assert unused_rec.money_impact_kind == "saved"

    combined_rec = recommend_renewal_action(
        0.85,
        0.78,
        role_config=employee,
        days_to_deadline=12,
        monthly_cost=Decimal("1200.00"),
        actual_uses=9,
        merchant="CityFit Gym",
        monthly_budget=budget,
        total_active_spend=Decimal("3200.00"),
    )
    assert combined_rec.action == "renew"
    assert "exceed your" in combined_rec.reason
