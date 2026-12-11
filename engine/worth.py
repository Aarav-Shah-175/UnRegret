"""Pure-Python worthiness scoring, allocation, renewal rules, and template buddy notes.

MUST remain strictly free of Django imports.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from engine.rules import RoleConfig, has_sufficient_pattern_data

_TWO_PLACES = Decimal("0.01")

DEFAULT_COST_BASELINES: dict[str, Decimal] = {
    "INR": Decimal("200.00"),
    "USD": Decimal("5.00"),
    "EUR": Decimal("5.00"),
    "GBP": Decimal("4.00"),
    "CAD": Decimal("6.00"),
    "AUD": Decimal("7.00"),
}
FALLBACK_COST_BASELINE = Decimal("100.00")

GUIDANCE_DISCLAIMER = "Guidance only based on your numbers — not financial advice."


@dataclass(frozen=True)
class CostScoreResult:
    """Result of comparing an item's cost per use against a history or generic baseline."""

    score: float
    baseline_cost: Decimal
    baseline_source: str
    baseline_label: str


@dataclass(frozen=True)
class WorthResult:
    """Weighted worthiness score breakdown (0.0 to 1.0)."""

    worth_score: float
    utilization_component: float
    cost_score: float
    rating_norm: float
    cost_baseline: Decimal
    cost_baseline_source: str
    cost_baseline_label: str
    verdict: str
    verdict_label: str
    verdict_tone: str
    data_thin: bool
    explanation: str


@dataclass(frozen=True)
class RenewalRecommendation:
    """Actionable manual renewal suggestion for a tracked commitment."""

    action: str
    action_label: str
    reason: str
    deadline_note: str
    money_impact_amount: Decimal
    money_impact_kind: str
    next_steps: tuple[str, ...]
    disclaimer: str


@dataclass(frozen=True)
class AllocationInput:
    """Single item passed to the pure budget allocation calculator."""

    item_id: int
    merchant: str
    category: str
    monthly_cost: Decimal
    worth_score: float
    preference_weight: int = 3


@dataclass(frozen=True)
class AllocationShare:
    """Computed discretionary share and explanation for one item."""

    item_id: int
    merchant: str
    category: str
    monthly_cost: Decimal
    worth_score: float
    preference_weight: int
    raw_weight_score: float
    suggested_share: Decimal
    pct_of_budget: float
    was_capped_by_cost: bool
    explanation: str


@dataclass(frozen=True)
class AllocationResult:
    """Full allocation split across items plus leftover breathing room."""

    discretionary_budget: Decimal
    total_allocated: Decimal
    leftover: Decimal
    leftover_pct: float
    items: tuple[AllocationShare, ...]
    data_thin: bool
    thin_data_note: str | None


@dataclass(frozen=True)
class BuddyNote:
    """Template-based companion note and deterministic tap-reply options."""

    message: str
    tap_replies: tuple[str, ...]
    reply_answers: dict[str, str]


def _quantize_money(val: Decimal) -> Decimal:
    return val.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def _to_decimal(value: Decimal | int | float) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _exceeds_monthly_budget(
    monthly_cost: Decimal | None,
    monthly_budget: Decimal | None,
) -> bool:
    return (
        monthly_budget is not None
        and monthly_budget > Decimal("0")
        and monthly_cost is not None
        and monthly_cost > monthly_budget
    )


def _is_actively_used(
    utilization: float | None,
    threshold: float,
    actual_uses: int,
) -> bool:
    return (utilization is not None and utilization >= threshold and actual_uses > 0) or (
        utilization is None and actual_uses >= 3
    )


def compute_cost_per_use_score(
    cost_per_use: Decimal | int | float,
    *,
    category_history_costs: Sequence[Decimal | int | float] = (),
    currency: str = "INR",
    custom_baselines: Mapping[str, Decimal] | None = None,
) -> CostScoreResult:
    """Score cost-per-use on [0, 1] using category history or a labeled generic baseline."""
    cpu = _to_decimal(cost_per_use)
    if cpu < Decimal("0"):
        raise ValueError("cost_per_use cannot be negative")

    valid_history = [
        float(c) for c in category_history_costs if c is not None and Decimal(str(c)) > Decimal("0")
    ]
    baselines = custom_baselines or DEFAULT_COST_BASELINES
    generic_baseline = baselines.get(currency.strip().upper(), FALLBACK_COST_BASELINE)

    if valid_history:
        baseline = _quantize_money(Decimal(str(median(valid_history))))
        if baseline <= Decimal("0"):
            baseline = generic_baseline
            source = "generic_default"
            label = f"Generic baseline ({currency.upper()} {baseline})"
        else:
            source = "category_history"
            label = f"Your category median ({currency.upper()} {baseline})"
    else:
        baseline = generic_baseline
        source = "generic_default"
        label = f"Generic baseline ({currency.upper()} {baseline})"

    if cpu <= Decimal("0"):
        score = 1.0
    else:
        score = round(float(baseline / (baseline + cpu)), 4)

    return CostScoreResult(
        score=score,
        baseline_cost=baseline,
        baseline_source=source,
        baseline_label=label,
    )


def compute_worth_score(
    utilization: float | None,
    cost_per_use: Decimal | int | float,
    *,
    category_history_costs: Sequence[Decimal | int | float] = (),
    currency: str = "INR",
    user_rating: int | None = None,
    role_config: RoleConfig | None = None,
    actual_uses: int = 0,
    custom_baselines: Mapping[str, Decimal] | None = None,
    monthly_cost: Decimal | None = None,
    monthly_budget: Decimal | None = None,
) -> WorthResult:
    """Compute weighted worthiness ``w = 0.5*min(u,1) + 0.3*cost_score + 0.2*rating``."""
    util_norm = min(max(0.0, float(utilization)), 1.0) if utilization is not None else 0.5

    if user_rating is None:
        rating_norm = 0.5
    else:
        bounded_rating = max(1, min(5, int(user_rating)))
        rating_norm = round((bounded_rating - 1) / 4.0, 4)

    cost_res = compute_cost_per_use_score(
        cost_per_use,
        category_history_costs=category_history_costs,
        currency=currency,
        custom_baselines=custom_baselines,
    )

    raw_w = 0.5 * util_norm + 0.3 * cost_res.score + 0.2 * rating_norm
    worth_score = round(min(1.0, max(0.0, raw_w)), 2)

    threshold = role_config.renewal_utilization_threshold if role_config else 0.40
    data_thin = (
        utilization is None or actual_uses == 0 or cost_res.baseline_source == "generic_default"
    )

    if utilization is not None and utilization < threshold and worth_score < 0.55:
        verdict = "regret"
        verdict_label = "Regret"
        verdict_tone = "regret"
    elif worth_score < 0.40:
        verdict = "regret"
        verdict_label = "Regret"
        verdict_tone = "regret"
    elif worth_score >= 0.65 and (utilization is None or utilization >= threshold):
        verdict = "worth_it"
        verdict_label = "Worth it"
        verdict_tone = "good"
    else:
        verdict = "okay"
        verdict_label = "Okay"
        verdict_tone = "okay"

    over_budget = _exceeds_monthly_budget(monthly_cost, monthly_budget)
    actively_used = _is_actively_used(utilization, threshold, actual_uses)
    budget_note = ""
    if over_budget:
        if actively_used:
            verdict = "okay"
            verdict_label = "Over budget"
            verdict_tone = "okay"
            budget_note = (
                " Exceeds your monthly budget target — since you actively use it, "
                "consider raising your budget."
            )
        else:
            worth_score = min(worth_score, 0.35)
            verdict = "regret"
            verdict_label = "Regret"
            verdict_tone = "regret"
            budget_note = " Exceeds your monthly budget without regular usage — not worth keeping."

    rating_note = "default 0.50 (unrated)" if user_rating is None else f"{rating_norm:.2f}"
    explanation = (
        f"50% goal fit ({round(util_norm * 100)}%) + "
        f"30% cost score ({round(cost_res.score * 100)}%, {cost_res.baseline_label}) + "
        f"20% rating ({rating_note}).{budget_note}"
    )

    return WorthResult(
        worth_score=worth_score,
        utilization_component=round(util_norm, 4),
        cost_score=cost_res.score,
        rating_norm=rating_norm,
        cost_baseline=cost_res.baseline_cost,
        cost_baseline_source=cost_res.baseline_source,
        cost_baseline_label=cost_res.baseline_label,
        verdict=verdict,
        verdict_label=verdict_label,
        verdict_tone=verdict_tone,
        data_thin=data_thin,
        explanation=explanation,
    )


def recommend_renewal_action(
    utilization: float | None,
    worth_score: float,
    *,
    role_config: RoleConfig,
    days_to_deadline: int | None,
    monthly_cost: Decimal,
    actual_uses: int = 0,
    cancel_deadline_label: str = "No cancel deadline set",
    merchant: str = "this subscription",
    cycle_day_label: str | None = None,
    monthly_budget: Decimal | None = None,
    total_active_spend: Decimal | None = None,
    budget_label: str | None = None,
    cost_label: str | None = None,
    overage_label: str | None = None,
) -> RenewalRecommendation:
    """Recommend Renew, Raise budget, Downgrade, Pause, or Cancel purely from computed metrics."""
    threshold = role_config.renewal_utilization_threshold
    clean_cost = max(Decimal("0.00"), _quantize_money(monthly_cost))
    pace_prefix = f"On {cycle_day_label}, pace" if cycle_day_label else "Usage"

    over_budget = _exceeds_monthly_budget(clean_cost, monthly_budget)
    actively_used = _is_actively_used(utilization, threshold, actual_uses)
    item_cost_txt = cost_label or str(clean_cost)
    budget_txt = budget_label or (str(_quantize_money(monthly_budget)) if monthly_budget else "")

    if over_budget and actively_used and monthly_budget is not None:
        overage = _quantize_money(clean_cost - monthly_budget)
        overage_txt = overage_label or str(overage)
        util_txt = (
            f"{round(utilization * 100)}%" if utilization is not None else f"{actual_uses} uses"
        )
        action = "adjust_budget"
        action_label = "Raise budget"
        reason = (
            f"{merchant} costs {item_cost_txt}/mo, which is {overage_txt}/mo above your "
            f"{budget_txt} monthly budget — since you actively use it ({util_txt}), "
            "raise your budget or trim other items if you want to keep it."
        )
        impact_amount = overage
        impact_kind = "budget"
        next_steps: tuple[str, ...] = (
            f"Raise your monthly budget in Settings by at least {overage_txt}/mo for {merchant}.",
            "Or review Budget split to see if other subscriptions can make room.",
        )
    elif over_budget:
        action = "cancel"
        action_label = "Cancel"
        reason = (
            f"{merchant} ({item_cost_txt}/mo) already exceeds your {budget_txt} monthly budget "
            "without steady usage — not worth keeping at this price."
        )
        impact_amount = clean_cost
        impact_kind = "saved"
        next_steps = (
            f"Sign in to {merchant} and cancel or switch to a plan under your budget.",
            "Confirm Cancelled in UnRegret so your active total drops cleanly.",
        )
    elif utilization is not None and utilization >= threshold and worth_score >= 0.55:
        action = "renew"
        action_label = "Renew"
        reason = (
            f"{pace_prefix} is reaching {round(utilization * 100)}% of your plan "
            f"(worth score {worth_score:.2f}), which sits cleanly above your "
            f"{round(threshold * 100)}% keep threshold."
        )
        if (
            monthly_budget is not None
            and monthly_budget > Decimal("0")
            and total_active_spend is not None
            and total_active_spend > monthly_budget
        ):
            reason += f" Note: total active subscriptions exceed your {budget_txt} budget."
        impact_amount = clean_cost
        impact_kind = "spent"
        next_steps = (
            f"Keep {merchant} active for the upcoming cycle.",
            "Keep logging quick check-ins so your trend stays honest.",
        )
    elif utilization is not None and 0.15 <= utilization < threshold:
        action = "downgrade"
        action_label = "Downgrade"
        reason = (
            f"{pace_prefix} is {round(utilization * 100)}%, below your "
            f"{round(threshold * 100)}% threshold, though you still use it occasionally."
        )
        if role_config.suggest_cheaper_or_student_plan:
            reason += (
                " Checking a student discount or lighter plan could save without losing access."
            )
        impact_amount = _quantize_money(clean_cost * Decimal("0.50"))
        impact_kind = "saved"
        next_steps = (
            f"Check {merchant}'s account page for a cheaper or student tier.",
            "If switching, take action before your cancel deadline.",
        )
    elif utilization is None:
        if actual_uses == 0 and days_to_deadline is not None and days_to_deadline <= 7:
            action = "cancel"
            action_label = "Cancel"
            reason = (
                f"Your cancel window ends soon ({cancel_deadline_label}) with "
                "zero logged uses and no goal set yet."
            )
            impact_amount = clean_cost
            impact_kind = "saved"
            next_steps = (
                f"Cancel {merchant} manually via its account page if you aren't using it.",
                "Mark it Cancelled in UnRegret once done.",
            )
        else:
            action = "pause"
            action_label = "Pause"
            reason = (
                "No monthly goal is set yet and usage data is still light — "
                "setting a small goal or pausing briefly prevents autopilot spending."
            )
            impact_amount = clean_cost
            impact_kind = "saved"
            next_steps = (
                "Set a 30-day usage goal so we can measure value fairly.",
                f"Or look for a pause option on {merchant}'s billing page.",
            )
    elif actual_uses > 0 and utilization < 0.15 and worth_score >= 0.30:
        action = "pause"
        action_label = "Pause"
        reason = f"With {round(utilization * 100)}% usage, {merchant} is barely active right now."
        impact_amount = clean_cost
        impact_kind = "saved"
        next_steps = (
            f"Check if {merchant} lets you pause for 1 month instead of losing history.",
            "Restart only when you have time to use it regularly.",
        )
    else:
        action = "cancel"
        action_label = "Cancel"
        reason = (
            f"Usage is low ({round(utilization * 100)}%) and worth score is "
            f"{worth_score:.2f}, below your {round(threshold * 100)}% review mark."
        )
        impact_amount = clean_cost
        impact_kind = "saved"
        next_steps = (
            f"Sign in to {merchant} and cancel before the deadline.",
            "Confirm Cancelled in UnRegret so your active total drops cleanly.",
        )

    return RenewalRecommendation(
        action=action,
        action_label=action_label,
        reason=reason,
        deadline_note=cancel_deadline_label,
        money_impact_amount=impact_amount,
        money_impact_kind=impact_kind,
        next_steps=next_steps,
        disclaimer=GUIDANCE_DISCLAIMER,
    )


def compute_budget_allocation(
    items: Sequence[AllocationInput],
    discretionary_budget: Decimal | int | float,
) -> AllocationResult:
    """Compute category-neutral budget split ``(p * (0.5 + w)) / sum`` capped at real cost."""
    budget_dec = _to_decimal(discretionary_budget)
    budget = max(Decimal("0.00"), _quantize_money(budget_dec))

    if not items:
        return AllocationResult(
            discretionary_budget=budget,
            total_allocated=Decimal("0.00"),
            leftover=budget,
            leftover_pct=100.0 if budget > Decimal("0") else 0.0,
            items=(),
            data_thin=True,
            thin_data_note=(
                "No active recurring items yet. Add one or two commitments to see "
                "how your discretionary budget fits."
            ),
        )

    weighted_pairs: list[tuple[AllocationInput, int, float]] = []
    for item in items:
        p = max(1, min(5, int(item.preference_weight)))
        w = max(0.0, min(1.0, float(item.worth_score)))
        raw_score = p * (0.5 + w)
        weighted_pairs.append((item, p, raw_score))

    sum_scores = sum(score for _, _, score in weighted_pairs) or 1.0

    raw_shares: list[Decimal] = []
    capped_flags: list[bool] = []
    for item, _, raw_score in weighted_pairs:
        if budget <= Decimal("0"):
            raw_shares.append(Decimal("0.00"))
            capped_flags.append(False)
            continue
        uncapped = budget * Decimal(str(raw_score / sum_scores))
        real_cost = max(Decimal("0.00"), _quantize_money(item.monthly_cost))
        capped_val = min(uncapped, real_cost)
        share = _quantize_money(capped_val)
        raw_shares.append(share)
        capped_flags.append(_quantize_money(uncapped) > real_cost and share == real_cost)

    total_allocated = _quantize_money(sum(raw_shares, Decimal("0.00")))
    if budget > Decimal("0") and total_allocated > budget and raw_shares:
        excess = _quantize_money(total_allocated - budget)
        max_idx = max(range(len(raw_shares)), key=lambda i: raw_shares[i])
        raw_shares[max_idx] = max(Decimal("0.00"), _quantize_money(raw_shares[max_idx] - excess))
        total_allocated = _quantize_money(sum(raw_shares, Decimal("0.00")))

    shares_out: list[AllocationShare] = []
    for idx, (item, p, raw_score) in enumerate(weighted_pairs):
        share = raw_shares[idx]
        was_capped = capped_flags[idx]
        pct = round(float(share / budget) * 100.0, 1) if budget > Decimal("0") else 0.0
        if budget <= Decimal("0"):
            explanation = "Set a discretionary budget above zero to see suggested shares."
        elif was_capped:
            explanation = (
                f"Importance {p}/5 × worth {item.worth_score:.2f}; "
                "capped at this item's actual cost."
            )
        else:
            explanation = (
                f"Importance {p}/5 × worth {item.worth_score:.2f} gives a {pct:.1f}% share."
            )
        shares_out.append(
            AllocationShare(
                item_id=item.item_id,
                merchant=item.merchant,
                category=item.category,
                monthly_cost=max(Decimal("0.00"), _quantize_money(item.monthly_cost)),
                worth_score=round(max(0.0, min(1.0, item.worth_score)), 2),
                preference_weight=p,
                raw_weight_score=round(raw_score, 3),
                suggested_share=share,
                pct_of_budget=pct,
                was_capped_by_cost=was_capped,
                explanation=explanation,
            )
        )

    leftover = max(Decimal("0.00"), _quantize_money(budget - total_allocated))
    used_pct = sum(s.pct_of_budget for s in shares_out)
    leftover_pct = round(max(0.0, 100.0 - used_pct), 1) if budget > Decimal("0") else 0.0

    data_thin = not has_sufficient_pattern_data(len(shares_out), minimum=3)
    thin_note = (
        "Data is still thin (fewer than 3 active commitments) — treat this "
        "split as a flexible rough guide."
        if data_thin
        else None
    )

    return AllocationResult(
        discretionary_budget=budget,
        total_allocated=total_allocated,
        leftover=leftover,
        leftover_pct=leftover_pct,
        items=tuple(shares_out),
        data_thin=data_thin,
        thin_data_note=thin_note,
    )


def build_template_buddy_note(
    *,
    merchant: str,
    actual_uses: int,
    promised_uses: int | None,
    utilization_pct: int | None,
    cost_per_use_formatted: str,
    amount_formatted: str,
    worth: WorthResult,
    recommendation: RenewalRecommendation,
    cancel_deadline_label: str,
    cycle_day_label: str | None = None,
    pace_pct: int | None = None,
) -> BuddyNote:
    """Build a calm, template-based companion note purely from computed facts (no AI)."""
    if cycle_day_label and pace_pct is not None:
        pct_text = f"{pace_pct}% pace on {cycle_day_label}"
    else:
        pct_text = f"{utilization_pct}%"

    if promised_uses is None:
        message = (
            f"You logged {actual_uses} use{'s' if actual_uses != 1 else ''} for {merchant} "
            f"({cost_per_use_formatted} per use). Worth score sits at {worth.worth_score:.2f} "
            "using neutral defaults until you pick a monthly goal."
        )
    elif worth.verdict == "worth_it":
        message = (
            f"Nice — you used {merchant} {actual_uses} of {promised_uses} planned days "
            f"({pct_text}, about {cost_per_use_formatted} per use). "
            f"At a worth score of {worth.worth_score:.2f}, it looks like it is pulling its weight."
        )
    elif worth.verdict == "okay":
        message = (
            f"You have logged {actual_uses} of {promised_uses} planned days on {merchant} "
            f"({pct_text}, {cost_per_use_formatted} each). "
            f"Worth score is {worth.worth_score:.2f} — steady, with room to check "
            "whether you want a lighter tier."
        )
    else:
        message = (
            f"{merchant} is at {actual_uses} of {promised_uses} planned days ({pct_text}, "
            f"{cost_per_use_formatted} per use, worth score {worth.worth_score:.2f}). "
            f"No guilt — plans shift. Next check: {cancel_deadline_label.lower()}."
        )

    replies = (
        "How was this scored?",
        "What does the recommendation mean?",
        "How do I decide without guilt?",
    )
    answers = {
        "How was this scored?": (
            f"Worth score {worth.worth_score:.2f} combines {worth.explanation} "
            f"Measured cycle price: {amount_formatted}."
        ),
        "What does the recommendation mean?": (
            f"Current nudge: {recommendation.action_label}. {recommendation.reason} "
            f"{GUIDANCE_DISCLAIMER}"
        ),
        "How do I decide without guilt?": (
            f"Compare {actual_uses} real uses ({cost_per_use_formatted} each) against how much "
            f"you value {merchant} this month — not what you hoped when signing up."
        ),
    }

    return BuddyNote(message=message, tap_replies=replies, reply_answers=answers)


def answer_template_question(
    question: str,
    *,
    note: BuddyNote,
    recommendation: RenewalRecommendation,
    worth: WorthResult,
    merchant: str,
) -> str:
    """Answer a single scoped item question deterministically when AI is off."""
    q = question.strip().lower()
    if any(word in q for word in ("overwhelmed", "hopeless", "can't cope", "crisis", "panic")):
        return (
            "If money stress feels really heavy right now, please be gentle with yourself — "
            "talking with someone you trust or a local support service can help carry it together. "
            "There is zero rush on subscriptions today."
        )
    lowered_answers = {k.lower(): v for k, v in note.reply_answers.items()}
    if q in lowered_answers:
        return lowered_answers[q]
    if any(word in q for word in ("score", "math", "formula", "calculat", "worth")):
        return note.reply_answers["How was this scored?"]
    if any(word in q for word in ("cancel", "pause", "downgrade", "renew", "save", "step")):
        steps = " ".join(recommendation.next_steps)
        return f"{recommendation.action_label}: {recommendation.reason} Next: {steps}"
    return (
        f"Template note for {merchant} (worth {worth.worth_score:.2f}): "
        f"{recommendation.action_label} suggested — {recommendation.reason} {GUIDANCE_DISCLAIMER}"
    )
