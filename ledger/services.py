"""Business logic services for commitments, promises, check-ins, and ledger summaries."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction
from django.db.models import QuerySet, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import UserProfile
from accounts.services import format_money, get_or_create_profile
from engine import (
    OptimismResult,
    RegretWindowAlert,
    RoleConfig,
    compute_cost_per_use,
    compute_optimism_multiplier,
    compute_utilization,
    evaluate_regret_window,
    get_role_config,
    normalize_monthly_cost,
)
from ledger.models import Commitment, PromisePlan, UsageEvent
from notifications.models import PromptLog


@dataclass(frozen=True)
class CommitmentSummary:
    """Computed metrics and calm display labels for a single commitment."""

    commitment: Commitment
    promised_uses: int | None
    actual_uses: int
    utilization: float | None
    utilization_pct: int | None
    bar_pct: int
    cost_per_use: Decimal
    cost_per_use_formatted: str
    amount_formatted: str
    monthly_equivalent: Decimal
    monthly_equivalent_formatted: str
    regret_alert: RegretWindowAlert | None
    is_below_threshold: bool
    verdict_tone: str
    verdict_label: str
    student_plan_hint: str | None
    cancel_deadline_label: str


@dataclass(frozen=True)
class TimelineEntry:
    """Upcoming payment row within the next 30 days."""

    commitment: Commitment
    due_date: date
    days_until: int
    amount_formatted: str
    cancel_deadline: date | None
    is_urgent: bool


@dataclass(frozen=True)
class DashboardSummary:
    """Aggregated real ledger metrics rendered on the signed-in dashboard."""

    active_count: int
    ending_soon_count: int
    monthly_commit_total: Decimal
    monthly_commit_formatted: str
    budget_label: str
    role_config: RoleConfig
    optimism: OptimismResult
    regret_alerts: list[CommitmentSummary]
    upcoming_timeline: list[TimelineEntry]
    checkin_candidate: CommitmentSummary | None
    business_split: dict[str, object] | None


def list_user_commitments(
    user: AbstractBaseUser,
    *,
    status_filter: str = "all",
    scope_filter: str = "all",
) -> QuerySet[Commitment]:
    """Return confirmed commitments strictly owned by ``user``."""
    qs = Commitment.objects.filter(user=user, confirmed=True).select_related("promise_plan")

    if status_filter == "active":
        qs = qs.filter(status__in=[Commitment.Status.ACTIVE, Commitment.Status.ENDING_SOON])
    elif status_filter == "ending":
        qs = qs.filter(status=Commitment.Status.ENDING_SOON)
    elif status_filter == "closed":
        qs = qs.filter(status__in=[Commitment.Status.CANCELLED, Commitment.Status.RENEWED])

    if scope_filter in (Commitment.ScopeTag.PERSONAL, Commitment.ScopeTag.BUSINESS):
        qs = qs.filter(personal_or_business=scope_filter)

    return qs.order_by("next_due", "-updated_at", "merchant")


def get_user_commitment_or_404(user: AbstractBaseUser, pk: int) -> Commitment:
    """Fetch a single commitment owned by ``user`` or raise Http404."""
    return get_object_or_404(
        Commitment.objects.select_related("promise_plan"),
        pk=pk,
        user=user,
    )


@transaction.atomic
def create_commitment_for_user(
    user: AbstractBaseUser,
    data: dict[str, object],
) -> Commitment:
    """Create a manually entered, confirmed commitment for ``user``."""
    commitment = Commitment(
        user=user,
        merchant=str(data["merchant"]).strip(),
        category=str(data.get("category") or "Other").strip() or "Other",
        amount=Decimal(str(data["amount"])),
        currency=str(data.get("currency") or "INR"),
        billing_cycle=str(data.get("billing_cycle") or Commitment.BillingCycle.MONTHLY),
        next_due=data.get("next_due"),  # type: ignore[arg-type]
        cancel_deadline=data.get("cancel_deadline"),  # type: ignore[arg-type]
        source=Commitment.Source.MANUAL,
        status=str(data.get("status") or Commitment.Status.ACTIVE),
        personal_or_business=str(data.get("personal_or_business") or Commitment.ScopeTag.PERSONAL),
        cancel_url=str(data.get("cancel_url") or ""),
        confirmed=True,
    )
    commitment.full_clean()
    commitment.save()
    return commitment


@transaction.atomic
def update_commitment_for_user(
    commitment: Commitment,
    data: dict[str, object],
) -> Commitment:
    """Update editable fields on a user's commitment."""
    editable_fields = (
        "merchant",
        "category",
        "amount",
        "currency",
        "billing_cycle",
        "next_due",
        "cancel_deadline",
        "status",
        "personal_or_business",
        "cancel_url",
    )
    for field in editable_fields:
        if field in data:
            value = data[field]
            if field == "merchant" and value is not None:
                value = str(value).strip()
            elif field == "category":
                value = str(value or "Other").strip() or "Other"
            setattr(commitment, field, value)
    commitment.full_clean()
    commitment.save()
    return commitment


@transaction.atomic
def set_promise_plan(
    commitment: Commitment,
    promised_uses_per_month: int | None,
) -> PromisePlan:
    """Create or update a commitment's monthly use goal (supports ``None``)."""
    plan, _ = PromisePlan.objects.update_or_create(
        commitment=commitment,
        defaults={"promised_uses_per_month": promised_uses_per_month},
    )
    return plan


@transaction.atomic
def record_usage_checkin(
    user: AbstractBaseUser,
    commitment: Commitment,
    *,
    choice: str,
    count: int = 1,
    event_date: date | None = None,
) -> tuple[UsageEvent | None, str]:
    """Record a one-tap check-in response (``yes``, ``no``, or ``count``)."""
    if commitment.user_id != user.id:
        raise ValueError("Cannot record check-in for another user's commitment.")

    day = event_date or timezone.localdate()
    question_key = f"checkin:{commitment.pk}:{day.isoformat()}"

    if choice == "no":
        PromptLog.objects.create(user=user, question_key=question_key, skipped=True)
        return None, "Got it — noted no use for today. Honest data helps without guilt."

    bounded_count = 1 if choice == "yes" else max(1, min(int(count), 60))
    event = UsageEvent.objects.create(
        commitment=commitment,
        date=day,
        count=bounded_count,
    )
    PromptLog.objects.create(user=user, question_key=question_key, skipped=False)
    noun = "use" if bounded_count == 1 else "uses"
    return event, f"Nice — logged {bounded_count} {noun} for {commitment.merchant}."


@transaction.atomic
def close_commitment(
    commitment: Commitment,
    *,
    new_status: str,
) -> Commitment:
    """Close or mark a commitment as cancelled or renewed."""
    if new_status not in (Commitment.Status.CANCELLED, Commitment.Status.RENEWED):
        raise ValueError(f"Unsupported closing status: {new_status}")
    commitment.status = new_status
    commitment.save(update_fields=["status", "updated_at"])
    return commitment


def get_actual_uses_by_commitment(
    commitments: Sequence[Commitment],
    *,
    today: date | None = None,
) -> dict[int, int]:
    """Aggregate real UsageEvent counts cleanly for a batch of commitments.

    Recurring commitments count uses in the trailing 30 days (including today),
    matching the monthly usage goal cadence; one-time purchases count all uses.
    """
    if not commitments:
        return {}

    ref_day = today or timezone.localdate()
    window_start = ref_day - timedelta(days=29)

    recurring_ids = [
        c.pk for c in commitments if c.billing_cycle != Commitment.BillingCycle.ONE_TIME
    ]
    one_time_ids = [
        c.pk for c in commitments if c.billing_cycle == Commitment.BillingCycle.ONE_TIME
    ]

    totals: dict[int, int] = {c.pk: 0 for c in commitments}

    if recurring_ids:
        rows = (
            UsageEvent.objects.filter(
                commitment_id__in=recurring_ids,
                date__gte=window_start,
                date__lte=ref_day,
            )
            .values("commitment_id")
            .annotate(total=Sum("count"))
        )
        for row in rows:
            totals[row["commitment_id"]] = int(row["total"] or 0)

    if one_time_ids:
        rows = (
            UsageEvent.objects.filter(
                commitment_id__in=one_time_ids,
                date__lte=ref_day,
            )
            .values("commitment_id")
            .annotate(total=Sum("count"))
        )
        for row in rows:
            totals[row["commitment_id"]] = int(row["total"] or 0)

    return totals


def _format_cancel_deadline_label(cancel_deadline: date | None, today: date) -> str:
    if cancel_deadline is None:
        return "No cancel deadline set"
    days_left = (cancel_deadline - today).days
    if days_left < 0:
        return f"Cancel window passed ({cancel_deadline.strftime('%b %d')})"
    if days_left == 0:
        return "Last day to cancel today"
    if days_left == 1:
        return "1 day left to cancel"
    return f"{days_left} days left to cancel"


def summarize_commitments(
    commitments: Iterable[Commitment],
    *,
    profile: UserProfile,
    today: date | None = None,
) -> list[CommitmentSummary]:
    """Build engine-backed worthiness summaries for an iterable of commitments."""
    items = list(commitments)
    if not items:
        return []

    ref_day = today or timezone.localdate()
    role_config = get_role_config(profile.role)
    uses_map = get_actual_uses_by_commitment(items, today=ref_day)
    summaries: list[CommitmentSummary] = []

    for item in items:
        try:
            plan = item.promise_plan
            promised = plan.promised_uses_per_month
        except PromisePlan.DoesNotExist:
            promised = None

        actual = uses_map.get(item.pk, 0)
        utilization = compute_utilization(actual, promised)
        util_pct = round(utilization * 100) if utilization is not None else None
        bar_pct = min(100, util_pct) if util_pct is not None else 0

        cost_per_use = compute_cost_per_use(item.amount, actual)
        monthly_eq = normalize_monthly_cost(item.amount, item.billing_cycle)

        active_status = item.status in (
            Commitment.Status.ACTIVE,
            Commitment.Status.ENDING_SOON,
        )
        regret_alert = (
            evaluate_regret_window(
                item.cancel_deadline,
                ref_day,
                utilization,
                renewal_threshold=role_config.renewal_utilization_threshold,
            )
            if active_status
            else None
        )

        is_below = (
            utilization is not None and utilization < role_config.renewal_utilization_threshold
        )

        if item.status == Commitment.Status.CANCELLED:
            verdict_tone = "okay"
            verdict_label = "Cancelled"
        elif item.status == Commitment.Status.RENEWED:
            verdict_tone = "good"
            verdict_label = "Renewed"
        elif regret_alert and regret_alert.urgency in ("critical", "urgent"):
            verdict_tone = "regret"
            verdict_label = "Decision window"
        elif utilization is None:
            verdict_tone = "okay"
            verdict_label = "Promise not set"
        elif is_below:
            verdict_tone = "regret"
            verdict_label = "Low use"
        else:
            verdict_tone = "good"
            verdict_label = "Worth it"

        student_hint = None
        if (
            active_status
            and role_config.suggest_cheaper_or_student_plan
            and (is_below or (regret_alert and regret_alert.is_below_threshold))
        ):
            student_hint = (
                "Student tip: worth checking whether a student discount or "
                "lighter plan is available before renewal."
            )

        summaries.append(
            CommitmentSummary(
                commitment=item,
                promised_uses=promised,
                actual_uses=actual,
                utilization=utilization,
                utilization_pct=util_pct,
                bar_pct=bar_pct,
                cost_per_use=cost_per_use,
                cost_per_use_formatted=format_money(cost_per_use, item.currency, profile.locale),
                amount_formatted=format_money(item.amount, item.currency, profile.locale),
                monthly_equivalent=monthly_eq,
                monthly_equivalent_formatted=format_money(
                    monthly_eq, item.currency, profile.locale
                ),
                regret_alert=regret_alert,
                is_below_threshold=is_below,
                verdict_tone=verdict_tone,
                verdict_label=verdict_label,
                student_plan_hint=student_hint,
                cancel_deadline_label=_format_cancel_deadline_label(item.cancel_deadline, ref_day),
            )
        )

    return summaries


def summarize_commitment(
    commitment: Commitment,
    *,
    profile: UserProfile,
    today: date | None = None,
) -> CommitmentSummary:
    """Build an engine-backed worthiness summary for a single commitment."""
    return summarize_commitments([commitment], profile=profile, today=today)[0]


def get_upcoming_timeline(
    user: AbstractBaseUser,
    *,
    profile: UserProfile | None = None,
    today: date | None = None,
    window_days: int = 30,
) -> list[TimelineEntry]:
    """Return confirmed non-cancelled payments due in the next ``window_days``."""
    ref_day = today or timezone.localdate()
    end_day = ref_day + timedelta(days=window_days)
    user_profile = profile or get_or_create_profile(user)

    items = Commitment.objects.filter(
        user=user,
        confirmed=True,
        status__in=[
            Commitment.Status.ACTIVE,
            Commitment.Status.ENDING_SOON,
            Commitment.Status.RENEWED,
        ],
        next_due__isnull=False,
        next_due__gte=ref_day,
        next_due__lte=end_day,
    ).order_by("next_due", "merchant")

    entries: list[TimelineEntry] = []
    for item in items:
        if item.next_due is None:
            continue
        days_until = (item.next_due - ref_day).days
        deadline_urgent = (
            item.cancel_deadline is not None and 0 <= (item.cancel_deadline - ref_day).days <= 7
        )
        entries.append(
            TimelineEntry(
                commitment=item,
                due_date=item.next_due,
                days_until=days_until,
                amount_formatted=format_money(item.amount, item.currency, user_profile.locale),
                cancel_deadline=item.cancel_deadline,
                is_urgent=days_until <= 7 or deadline_urgent,
            )
        )
    return entries


def summarize_user_dashboard(
    user: AbstractBaseUser,
    *,
    today: date | None = None,
) -> DashboardSummary:
    """Compute real ledger summaries, regret alerts, optimism ratio, and timeline."""
    ref_day = today or timezone.localdate()
    profile = get_or_create_profile(user)
    role_config = get_role_config(profile.role)

    all_confirmed = list(list_user_commitments(user, status_filter="all"))
    summaries = summarize_commitments(all_confirmed, profile=profile, today=ref_day)

    active_summaries = [
        s
        for s in summaries
        if s.commitment.status in (Commitment.Status.ACTIVE, Commitment.Status.ENDING_SOON)
    ]
    ending_soon_count = sum(
        1
        for s in active_summaries
        if s.commitment.status == Commitment.Status.ENDING_SOON
        or (s.regret_alert is not None and s.regret_alert.days_left <= 7)
    )

    monthly_total = sum(
        (s.monthly_equivalent for s in active_summaries),
        Decimal("0.00"),
    )

    ratios = [s.utilization for s in summaries if s.utilization is not None]
    optimism = compute_optimism_multiplier(ratios)

    regret_alerts = sorted(
        [s for s in active_summaries if s.regret_alert is not None],
        key=lambda s: s.regret_alert.days_left if s.regret_alert else 999,
    )

    upcoming_timeline = get_upcoming_timeline(user, profile=profile, today=ref_day, window_days=30)

    recurring_active = [
        s
        for s in active_summaries
        if s.commitment.billing_cycle != Commitment.BillingCycle.ONE_TIME
    ]
    checkin_candidate = (
        recurring_active[0]
        if recurring_active
        else (active_summaries[0] if active_summaries else None)
    )

    business_split: dict[str, object] | None = None
    if role_config.separate_personal_business:
        personal = [
            s
            for s in active_summaries
            if s.commitment.personal_or_business == Commitment.ScopeTag.PERSONAL
        ]
        business = [
            s
            for s in active_summaries
            if s.commitment.personal_or_business == Commitment.ScopeTag.BUSINESS
        ]
        personal_sum = sum((s.monthly_equivalent for s in personal), Decimal("0.00"))
        business_sum = sum((s.monthly_equivalent for s in business), Decimal("0.00"))
        business_split = {
            "personal_count": len(personal),
            "personal_total": format_money(personal_sum, profile.currency, profile.locale),
            "business_count": len(business),
            "business_total": format_money(business_sum, profile.currency, profile.locale),
        }

    budget_label = (
        format_money(profile.monthly_budget, profile.currency, profile.locale)
        if profile.monthly_budget is not None
        else "Not set yet"
    )

    return DashboardSummary(
        active_count=len(active_summaries),
        ending_soon_count=ending_soon_count,
        monthly_commit_total=monthly_total,
        monthly_commit_formatted=format_money(monthly_total, profile.currency, profile.locale),
        budget_label=budget_label,
        role_config=role_config,
        optimism=optimism,
        regret_alerts=regret_alerts,
        upcoming_timeline=upcoming_timeline,
        checkin_candidate=checkin_candidate,
        business_split=business_split,
    )
