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

from accounts.models import PreferenceWeight, UserProfile
from accounts.services import format_money, get_or_create_profile
from engine import (
    AllocationInput,
    AllocationResult,
    BuddyNote,
    OptimismResult,
    RegretWindowAlert,
    RenewalRecommendation,
    RoleConfig,
    WorthResult,
    build_template_buddy_note,
    compute_budget_allocation,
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
    normalize_monthly_cost,
    recommend_renewal_action,
    scale_promised_for_cycle,
)
from ledger.models import Commitment, PromisePlan, UsageEvent
from notifications.etiquette import evaluate_checkin_etiquette
from notifications.models import PromptLog
from reports.models import MonthlyReview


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
    worth: WorthResult
    recommendation: RenewalRecommendation
    money_impact_formatted: str
    preference_weight: int
    user_rating: int | None
    buddy_note: BuddyNote
    student_plan_hint: str | None
    cancel_deadline_label: str
    paced_utilization: float | None = None
    paced_utilization_pct: int | None = None
    paced_cost_per_use: Decimal = Decimal("0.00")
    paced_cost_per_use_formatted: str = ""
    cycle_day: int | None = None
    cycle_length: int | None = None
    cycle_label: str | None = None
    tracking_window_label: str | None = None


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
    checkin_paused_message: str = ""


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
        cycle_start=data.get("cycle_start"),  # type: ignore[arg-type]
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
        "cycle_start",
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


def _active_usage_events_queryset(
    commitment: Commitment,
    *,
    today: date | None = None,
) -> QuerySet[UsageEvent]:
    """Return UsageEvents within the commitment's active tally window ordered newest-first."""
    ref_day = today or timezone.localdate()
    qs = UsageEvent.objects.filter(commitment=commitment, date__lte=ref_day)
    if commitment.billing_cycle != Commitment.BillingCycle.ONE_TIME:
        qs = qs.filter(date__gte=ref_day - timedelta(days=29))
    return qs.order_by("-date", "-created_at", "-id")


@transaction.atomic
def deduct_usage_uses(
    commitment: Commitment,
    *,
    amount: int = 1,
    today: date | None = None,
) -> int:
    """Subtract up to ``amount`` uses newest-first without ever storing negative counts."""
    remaining = max(1, min(int(amount), 60))
    removed = 0
    for event in _active_usage_events_queryset(commitment, today=today):
        if remaining <= 0:
            break
        if event.count <= remaining:
            used = int(event.count)
            event.delete()
            remaining -= used
            removed += used
        else:
            event.count = int(event.count) - remaining
            event.save(update_fields=["count"])
            removed += remaining
            remaining = 0
    return removed


@transaction.atomic
def delete_usage_event(
    user: AbstractBaseUser,
    commitment: Commitment,
    event_id: int,
) -> tuple[int, str]:
    """Delete a single logged UsageEvent belonging strictly to ``user`` and ``commitment``."""
    if commitment.user_id != user.id:
        raise ValueError("Cannot delete check-in for another user's commitment.")
    event = get_object_or_404(UsageEvent, pk=event_id, commitment=commitment)
    removed = int(event.count)
    day_label = event.date.strftime("%b %d, %Y")
    event.delete()
    noun = "use" if removed == 1 else "uses"
    return removed, f"Removed {removed} {noun} from {day_label} for {commitment.merchant}."


@transaction.atomic
def record_usage_checkin(
    user: AbstractBaseUser,
    commitment: Commitment,
    *,
    choice: str,
    count: int = 1,
    event_date: date | None = None,
) -> tuple[UsageEvent | None, str]:
    """Record a check-in (``yes``, ``no``, ``skip``, ``count``, ``minus``, or ``subtract``)."""
    if commitment.user_id != user.id:
        raise ValueError("Cannot record check-in for another user's commitment.")

    day = event_date or timezone.localdate()
    question_key = f"checkin:{commitment.pk}:{day.isoformat()}"

    if choice in ("no", "skip"):
        PromptLog.objects.create(user=user, question_key=question_key, skipped=True)
        if choice == "skip":
            return None, "No rush — skipped for now without cluttering your day."
        return None, "Got it — noted no use for today. Honest data helps without guilt."

    if choice in ("minus", "subtract"):
        requested = 1 if choice == "minus" else max(1, min(int(count), 60))
        removed = deduct_usage_uses(commitment, amount=requested, today=day)
        if removed == 0:
            return None, f"No logged uses left to remove for {commitment.merchant}."
        noun = "use" if removed == 1 else "uses"
        return None, f"Removed {removed} {noun} for {commitment.merchant}."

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


@transaction.atomic
def delete_commitment_for_user(user: AbstractBaseUser, pk: int) -> str:
    """Permanently delete a commitment owned strictly by ``user`` and return its merchant."""
    commitment = get_user_commitment_or_404(user, pk)
    merchant = commitment.merchant
    commitment.delete()
    return merchant


def get_actual_uses_by_commitment(
    commitments: Sequence[Commitment],
    *,
    today: date | None = None,
    period_mode: str = UserProfile.PeriodMode.CALENDAR_MONTH,
) -> dict[int, int]:
    """Aggregate real UsageEvent counts cleanly for a batch of commitments.

    In ``calendar_month`` mode, recurring commitments count uses in the trailing
    30 days; in ``billing_cycle`` mode, each recurring commitment counts uses across
    its active billing period derived from ``cycle_start`` and billing duration.
    One-time purchases always count all recorded uses.
    """
    if not commitments:
        return {}

    ref_day = today or timezone.localdate()
    one_time_ids = [
        c.pk for c in commitments if c.billing_cycle == Commitment.BillingCycle.ONE_TIME
    ]
    recurring = [c for c in commitments if c.billing_cycle != Commitment.BillingCycle.ONE_TIME]

    totals: dict[int, int] = {c.pk: 0 for c in commitments}

    if recurring:
        if period_mode == UserProfile.PeriodMode.BILLING_CYCLE:
            by_bounds: dict[tuple[date, date], list[int]] = {}
            for item in recurring:
                created_d = timezone.localtime(item.created_at).date() if item.created_at else None
                win = compute_cycle_window(
                    item.billing_cycle,
                    ref_day,
                    cycle_start=item.cycle_start,
                    next_due=item.next_due,
                    created_date=created_d,
                )
                if win is None:
                    continue
                upper = min(ref_day, win.end_date)
                if upper < win.start_date:
                    continue
                by_bounds.setdefault((win.start_date, upper), []).append(item.pk)

            for (start_d, end_d), cids in by_bounds.items():
                rows = (
                    UsageEvent.objects.filter(
                        commitment_id__in=cids,
                        date__gte=start_d,
                        date__lte=end_d,
                    )
                    .values("commitment_id")
                    .annotate(total=Sum("count"))
                )
                for row in rows:
                    totals[row["commitment_id"]] = int(row["total"] or 0)
        else:
            window_start = ref_day - timedelta(days=29)
            rows = (
                UsageEvent.objects.filter(
                    commitment_id__in=[c.pk for c in recurring],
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
    pace_by_cycle: bool = True,
    period_mode: str | None = None,
) -> list[CommitmentSummary]:
    """Build engine-backed worthiness, preference, and recommendation summaries."""
    items = list(commitments)
    if not items:
        return []

    ref_day = today or timezone.localdate()
    active_period_mode = period_mode or profile.period_tracking_mode
    role_config = get_role_config(profile.role)
    uses_map = get_actual_uses_by_commitment(items, today=ref_day, period_mode=active_period_mode)

    item_ids = [c.pk for c in items]
    pref_rows = PreferenceWeight.objects.filter(user=profile.user)
    item_weights: dict[int, int] = {}
    cat_weights: dict[str, int] = {}
    for pref in pref_rows:
        if pref.commitment_id is not None:
            item_weights[pref.commitment_id] = pref.weight
        elif pref.category:
            cat_weights[pref.category.strip().lower()] = pref.weight

    ratings_map: dict[int, int] = {}
    for review in MonthlyReview.objects.filter(
        user=profile.user,
        commitment_id__in=item_ids,
        user_rating__isnull=False,
    ).order_by("-month", "-updated_at"):
        if review.commitment_id not in ratings_map and review.user_rating is not None:
            ratings_map[review.commitment_id] = review.user_rating

    # Build user's own per-category historical cost per use (excluding items with 0 logged uses)
    all_user_items = list(Commitment.objects.filter(user=profile.user, confirmed=True))
    all_uses_map = get_actual_uses_by_commitment(
        all_user_items, today=ref_day, period_mode=active_period_mode
    )
    total_active_spend = sum(
        (
            normalize_monthly_cost(uc.amount, uc.billing_cycle)
            for uc in all_user_items
            if uc.status in (Commitment.Status.ACTIVE, Commitment.Status.ENDING_SOON)
        ),
        Decimal("0.00"),
    )
    category_cost_samples: dict[str, list[tuple[int, Decimal]]] = {}
    for uc in all_user_items:
        u_actual = all_uses_map.get(uc.pk, 0)
        if u_actual > 0:
            cat_key = uc.category.strip().lower()
            sample_cpu = compute_cost_per_use(uc.amount, u_actual)
            if pace_by_cycle:
                uc_created = timezone.localtime(uc.created_at).date() if uc.created_at else None
                if active_period_mode == UserProfile.PeriodMode.BILLING_CYCLE:
                    uc_win = compute_cycle_window(
                        uc.billing_cycle,
                        ref_day,
                        cycle_start=uc.cycle_start,
                        next_due=uc.next_due,
                        created_date=uc_created,
                    )
                    if uc_win is not None:
                        sample_cpu = compute_paced_cost_per_use(
                            uc.amount,
                            u_actual,
                            cycle_day=uc_win.cycle_day,
                            cycle_length=uc_win.cycle_length,
                        )
                else:
                    uc_progress = compute_cycle_progress(
                        uc.billing_cycle,
                        ref_day,
                        cycle_start=uc.cycle_start,
                        next_due=uc.next_due,
                        created_date=uc_created,
                    )
                    if uc_progress is not None:
                        sample_cpu = compute_paced_cost_per_use(
                            uc.amount,
                            u_actual,
                            cycle_day=uc_progress.cycle_day,
                            cycle_length=uc_progress.cycle_length,
                        )
            category_cost_samples.setdefault(cat_key, []).append((uc.pk, sample_cpu))
    for past_rev in MonthlyReview.objects.filter(
        user=profile.user, actual_use__gt=0
    ).select_related("commitment"):
        cat_key = past_rev.commitment.category.strip().lower()
        rev_cpu = compute_cost_per_use(past_rev.commitment.amount, past_rev.actual_use)
        category_cost_samples.setdefault(cat_key, []).append((past_rev.commitment_id, rev_cpu))

    summaries: list[CommitmentSummary] = []

    for item in items:
        try:
            plan = item.promise_plan
            raw_promised: int | None = plan.promised_uses_per_month
        except PromisePlan.DoesNotExist:
            raw_promised = None

        actual = uses_map.get(item.pk, 0)
        cost_per_use = compute_cost_per_use(item.amount, actual)
        monthly_eq = normalize_monthly_cost(item.amount, item.billing_cycle)
        created_d = timezone.localtime(item.created_at).date() if item.created_at else None

        tracking_window_label: str | None = None
        if active_period_mode == UserProfile.PeriodMode.BILLING_CYCLE:
            promised = scale_promised_for_cycle(raw_promised, item.billing_cycle)
            cycle_win = (
                compute_cycle_window(
                    item.billing_cycle,
                    ref_day,
                    cycle_start=item.cycle_start,
                    next_due=item.next_due,
                    created_date=created_d,
                )
                if pace_by_cycle
                else None
            )
            if cycle_win is not None:
                cycle_day: int | None = cycle_win.cycle_day
                cycle_length: int | None = cycle_win.cycle_length
                cycle_label: str | None = f"Day {cycle_day} of {cycle_length}"
                tracking_window_label = (
                    f"{cycle_win.start_date.strftime('%b %d')} – "
                    f"{cycle_win.end_date.strftime('%b %d, %Y')}"
                )
                paced_utilization = compute_paced_utilization(
                    actual,
                    promised,
                    cycle_day=cycle_day,
                    cycle_length=cycle_length,
                )
                paced_cpu = compute_paced_cost_per_use(
                    item.amount,
                    actual,
                    cycle_day=cycle_day,
                    cycle_length=cycle_length,
                )
            else:
                cycle_day = None
                cycle_length = None
                cycle_label = None
                paced_utilization = compute_utilization(actual, promised)
                paced_cpu = cost_per_use
        else:
            promised = raw_promised
            cycle_progress = (
                compute_cycle_progress(
                    item.billing_cycle,
                    ref_day,
                    cycle_start=item.cycle_start,
                    next_due=item.next_due,
                    created_date=created_d,
                )
                if pace_by_cycle
                else None
            )
            if cycle_progress is not None:
                paced_utilization = compute_paced_utilization(
                    actual,
                    promised,
                    cycle_day=cycle_progress.cycle_day,
                    cycle_length=cycle_progress.cycle_length,
                )
                paced_cpu = compute_paced_cost_per_use(
                    item.amount,
                    actual,
                    cycle_day=cycle_progress.cycle_day,
                    cycle_length=cycle_progress.cycle_length,
                )
                cycle_day = cycle_progress.cycle_day
                cycle_length = cycle_progress.cycle_length
                cycle_label = f"Day {cycle_day} of {cycle_length}"
            else:
                paced_utilization = compute_utilization(actual, promised)
                paced_cpu = cost_per_use
                cycle_day = None
                cycle_length = None
                cycle_label = None

        utilization = compute_utilization(actual, promised)
        util_pct = round(utilization * 100) if utilization is not None else None
        bar_pct = min(100, util_pct) if util_pct is not None else 0
        paced_util_pct = round(paced_utilization * 100) if paced_utilization is not None else None

        item_cat_key = item.category.strip().lower()
        peer_costs = [
            cpu for cid, cpu in category_cost_samples.get(item_cat_key, []) if cid != item.pk
        ]

        user_rating = ratings_map.get(item.pk)
        pref_weight = item_weights.get(item.pk, cat_weights.get(item_cat_key, 3))

        impact_base = monthly_eq if monthly_eq > Decimal("0.00") else item.amount
        applicable_budget = profile.monthly_budget if item.currency == profile.currency else None

        worth = compute_worth_score(
            paced_utilization,
            paced_cpu,
            category_history_costs=peer_costs,
            currency=item.currency,
            user_rating=user_rating,
            role_config=role_config,
            actual_uses=actual,
            monthly_cost=impact_base,
            monthly_budget=applicable_budget,
        )

        active_status = item.status in (
            Commitment.Status.ACTIVE,
            Commitment.Status.ENDING_SOON,
        )
        regret_alert = (
            evaluate_regret_window(
                item.cancel_deadline,
                ref_day,
                paced_utilization,
                renewal_threshold=role_config.renewal_utilization_threshold,
                cycle_day_label=cycle_label,
            )
            if active_status
            else None
        )

        is_below = (
            paced_utilization is not None
            and paced_utilization < role_config.renewal_utilization_threshold
        )

        days_to_deadline = (
            (item.cancel_deadline - ref_day).days if item.cancel_deadline is not None else None
        )
        cancel_label = _format_cancel_deadline_label(item.cancel_deadline, ref_day)
        amount_fmt = format_money(item.amount, item.currency, profile.locale)
        impact_fmt = format_money(impact_base, item.currency, profile.locale)
        budget_fmt = (
            format_money(applicable_budget, item.currency, profile.locale)
            if applicable_budget is not None
            else None
        )
        overage_fmt = (
            format_money(
                max(Decimal("0.00"), impact_base - applicable_budget),
                item.currency,
                profile.locale,
            )
            if applicable_budget is not None
            else None
        )

        recommendation = recommend_renewal_action(
            paced_utilization,
            worth.worth_score,
            role_config=role_config,
            days_to_deadline=days_to_deadline,
            monthly_cost=impact_base,
            actual_uses=actual,
            cancel_deadline_label=cancel_label,
            merchant=item.merchant,
            cycle_day_label=cycle_label,
            monthly_budget=applicable_budget,
            total_active_spend=total_active_spend if item.currency == profile.currency else None,
            budget_label=budget_fmt,
            cost_label=impact_fmt,
            overage_label=overage_fmt,
        )

        if item.status == Commitment.Status.CANCELLED:
            verdict_tone = "okay"
            verdict_label = "Cancelled"
        elif item.status == Commitment.Status.RENEWED:
            verdict_tone = "good"
            verdict_label = "Renewed"
        elif (
            regret_alert
            and regret_alert.urgency in ("critical", "urgent")
            and worth.verdict == "regret"
        ):
            verdict_tone = "regret"
            verdict_label = worth.verdict_label
        else:
            verdict_tone = worth.verdict_tone
            verdict_label = worth.verdict_label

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

        cpu_fmt = format_money(cost_per_use, item.currency, profile.locale)
        paced_cpu_fmt = format_money(paced_cpu, item.currency, profile.locale)
        buddy_note = build_template_buddy_note(
            merchant=item.merchant,
            actual_uses=actual,
            promised_uses=promised,
            utilization_pct=util_pct,
            cost_per_use_formatted=cpu_fmt,
            amount_formatted=amount_fmt,
            worth=worth,
            recommendation=recommendation,
            cancel_deadline_label=cancel_label,
            cycle_day_label=cycle_label,
            pace_pct=paced_util_pct,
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
                cost_per_use_formatted=cpu_fmt,
                amount_formatted=amount_fmt,
                monthly_equivalent=monthly_eq,
                monthly_equivalent_formatted=format_money(
                    monthly_eq, item.currency, profile.locale
                ),
                regret_alert=regret_alert,
                is_below_threshold=is_below,
                verdict_tone=verdict_tone,
                verdict_label=verdict_label,
                worth=worth,
                recommendation=recommendation,
                money_impact_formatted=format_money(
                    recommendation.money_impact_amount,
                    item.currency,
                    profile.locale,
                ),
                preference_weight=pref_weight,
                user_rating=user_rating,
                buddy_note=buddy_note,
                student_plan_hint=student_hint,
                cancel_deadline_label=cancel_label,
                paced_utilization=paced_utilization,
                paced_utilization_pct=paced_util_pct,
                paced_cost_per_use=paced_cpu,
                paced_cost_per_use_formatted=paced_cpu_fmt,
                cycle_day=cycle_day,
                cycle_length=cycle_length,
                cycle_label=cycle_label,
                tracking_window_label=tracking_window_label,
            )
        )

    return summaries


def summarize_commitment(
    commitment: Commitment,
    *,
    profile: UserProfile,
    today: date | None = None,
    pace_by_cycle: bool = True,
) -> CommitmentSummary:
    """Build an engine-backed worthiness summary for a single commitment."""
    return summarize_commitments(
        [commitment],
        profile=profile,
        today=today,
        pace_by_cycle=pace_by_cycle,
    )[0]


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

    ratios = [s.paced_utilization for s in summaries if s.paced_utilization is not None]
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
    ordered_pool = recurring_active if recurring_active else active_summaries
    etiquette = evaluate_checkin_etiquette(
        user,
        profile,
        [s.commitment.pk for s in ordered_pool],
    )
    by_pk = {s.commitment.pk: s for s in ordered_pool}
    checkin_candidate = by_pk.get(etiquette.candidate_id) if etiquette.candidate_id else None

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
        checkin_paused_message=etiquette.paused_message,
    )


@transaction.atomic
def set_commitment_preference_and_rating(
    user: AbstractBaseUser,
    commitment: Commitment,
    *,
    preference_weight: int | None = None,
    user_rating: int | None = None,
    today: date | None = None,
) -> tuple[int, int | None]:
    """Persist user's importance weight (1..5) and/or 'was it worth it?' rating (1..5)."""
    if commitment.user_id != user.id:
        raise ValueError("Cannot update preference or rating for another user's commitment.")

    saved_weight = 3
    if preference_weight is not None:
        bounded_w = max(1, min(5, int(preference_weight)))
        pref, _ = PreferenceWeight.objects.update_or_create(
            user=user,
            commitment=commitment,
            defaults={"weight": bounded_w, "category": commitment.category},
        )
        saved_weight = pref.weight
    else:
        existing_pref = PreferenceWeight.objects.filter(user=user, commitment=commitment).first()
        if existing_pref is not None:
            saved_weight = existing_pref.weight

    saved_rating: int | None = None
    ref_day = today or timezone.localdate()
    if user_rating is not None:
        bounded_r = max(1, min(5, int(user_rating)))
        month_start = ref_day.replace(day=1)
        actual_uses = get_actual_uses_by_commitment([commitment], today=ref_day).get(
            commitment.pk, 0
        )
        review, _ = MonthlyReview.objects.update_or_create(
            user=user,
            commitment=commitment,
            month=month_start,
            defaults={"user_rating": bounded_r, "actual_use": actual_uses},
        )
        saved_rating = review.user_rating

    return saved_weight, saved_rating


@transaction.atomic
def save_allocation_preferences(
    user: AbstractBaseUser,
    *,
    weights_by_id: dict[int, int],
) -> int:
    """Persist updated preference weights (1..5) for commitments owned by ``user``."""
    owned = Commitment.objects.filter(
        user=user,
        confirmed=True,
        pk__in=list(weights_by_id.keys()),
    )
    updated = 0
    for item in owned:
        weight_val = max(1, min(5, int(weights_by_id[item.pk])))
        PreferenceWeight.objects.update_or_create(
            user=user,
            commitment=item,
            defaults={"weight": weight_val, "category": item.category},
        )
        updated += 1
    return updated


@dataclass(frozen=True)
class AllocationViewRow:
    """Presentation row combining AllocationShare with formatted currency strings."""

    summary: CommitmentSummary
    seg_index: int
    cost_formatted: str
    suggested_formatted: str
    pct_of_budget: float
    was_capped_by_cost: bool
    explanation: str


@dataclass(frozen=True)
class AllocationPageData:
    """Structured context payload for the live Budget Allocation screen."""

    profile: UserProfile
    discretionary_budget: Decimal
    discretionary_budget_value: str
    total_allocated_formatted: str
    leftover_formatted: str
    leftover_pct: float
    rows: list[AllocationViewRow]
    result: AllocationResult


def summarize_user_allocation(
    user: AbstractBaseUser,
    *,
    discretionary_budget: Decimal | None = None,
    today: date | None = None,
) -> AllocationPageData:
    """Compute discretionary allocation splits for ``user``'s active recurring commitments."""
    ref_day = today or timezone.localdate()
    profile = get_or_create_profile(user)
    active_items = list(list_user_commitments(user, status_filter="active"))
    recurring = [c for c in active_items if c.billing_cycle != Commitment.BillingCycle.ONE_TIME]
    summaries = summarize_commitments(recurring, profile=profile, today=ref_day)

    if discretionary_budget is not None:
        target_budget = max(Decimal("0.00"), discretionary_budget)
    elif profile.monthly_budget is not None and profile.monthly_budget > Decimal("0.00"):
        target_budget = profile.monthly_budget
    else:
        target_budget = sum(
            (s.monthly_equivalent for s in summaries),
            Decimal("0.00"),
        )

    alloc_inputs = [
        AllocationInput(
            item_id=s.commitment.pk,
            merchant=s.commitment.merchant,
            category=s.commitment.category,
            monthly_cost=s.monthly_equivalent,
            worth_score=s.worth.worth_score,
            preference_weight=s.preference_weight,
        )
        for s in summaries
    ]
    result = compute_budget_allocation(alloc_inputs, target_budget)

    summary_by_id = {s.commitment.pk: s for s in summaries}
    rows: list[AllocationViewRow] = []
    for idx, share in enumerate(result.items):
        rows.append(
            AllocationViewRow(
                summary=summary_by_id[share.item_id],
                seg_index=idx % 5,
                cost_formatted=format_money(share.monthly_cost, profile.currency, profile.locale),
                suggested_formatted=format_money(
                    share.suggested_share, profile.currency, profile.locale
                ),
                pct_of_budget=share.pct_of_budget,
                was_capped_by_cost=share.was_capped_by_cost,
                explanation=share.explanation,
            )
        )

    return AllocationPageData(
        profile=profile,
        discretionary_budget=result.discretionary_budget,
        discretionary_budget_value=f"{result.discretionary_budget:.2f}".rstrip("0").rstrip(".")
        or "0",
        total_allocated_formatted=format_money(
            result.total_allocated, profile.currency, profile.locale
        ),
        leftover_formatted=format_money(result.leftover, profile.currency, profile.locale),
        leftover_pct=result.leftover_pct,
        rows=rows,
        result=result,
    )
