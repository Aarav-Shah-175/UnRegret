"""Pure-Python worthiness, regret-window, and role threshold rules.

This module MUST stay 100% free of Django imports so every calculation is
deterministic, portable, fast, and verifiable in isolation.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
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
