"""Monthly report aggregation, month-end review persistence, and CSV export services."""

from __future__ import annotations

import csv
import io
from calendar import monthrange
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from accounts.models import PreferenceWeight, UserProfile
from accounts.services import format_money, get_or_create_profile
from ai.gateway import phrase_note
from ai.memory import assemble_user_context
from engine import (
    AllocationInput,
    AllocationResult,
    OptimismResult,
    RenewalRecommendation,
    RoleConfig,
    WorthResult,
    compute_budget_allocation,
    compute_cost_per_use,
    compute_cycle_progress,
    compute_cycle_window,
    compute_optimism_multiplier,
    compute_paced_cost_per_use,
    compute_paced_utilization,
    compute_utilization,
    compute_worth_score,
    get_role_config,
    normalize_monthly_cost,
    prorate_calendar_month_target,
    recommend_renewal_action,
    scale_promised_for_cycle,
)
from ledger.models import Commitment, PromisePlan, UsageEvent
from ledger.services import summarize_commitments
from reports.models import MonthlyReview

_VALID_VERDICTS = {choice for choice, _ in MonthlyReview.Verdict.choices}
_VALID_RENEW_DECISIONS = {choice for choice, _ in MonthlyReview.RenewDecision.choices}
_VERDICT_TONES = {
    MonthlyReview.Verdict.WORTH_IT: "good",
    MonthlyReview.Verdict.OKAY: "okay",
    MonthlyReview.Verdict.REGRET: "regret",
}


@dataclass(frozen=True)
class MonthlyReportRow:
    """Single commitment's computed metrics and saved month-end review inputs."""

    commitment: Commitment
    promised_uses: int | None
    promised_chart_value: int
    actual_uses: int
    utilization: float | None
    utilization_pct: int | None
    monthly_equivalent: Decimal
    amount_formatted: str
    monthly_formatted: str
    cost_per_use: Decimal
    cost_per_use_formatted: str
    worth: WorthResult
    recommendation: RenewalRecommendation
    saved_review: MonthlyReview | None
    effective_verdict: str
    effective_verdict_label: str
    effective_verdict_tone: str
    effective_renew_decision: str
    user_rating: int | None
    preference_weight: int
    saved_completed: bool
    window_label: str | None = None
    goal_note: str | None = None


@dataclass(frozen=True)
class AllocationBarItem:
    """Presentation slice for the monthly report discretionary ratio bar."""

    merchant: str
    seg_index: int
    suggested_formatted: str
    pct_of_budget: float


@dataclass(frozen=True)
class MonthlyReportData:
    """Complete view & export payload for a user's monthly worthiness report."""

    month_start: date
    month_end: date
    month_iso: str
    month_label: str
    prev_month_iso: str
    next_month_iso: str
    is_future_month: bool
    profile: UserProfile
    role_config: RoleConfig
    rows: list[MonthlyReportRow]
    optimism: OptimismResult
    monthly_budget: Decimal | None
    total_spent: Decimal
    potential_savings: Decimal
    projected_spend: Decimal
    budget_formatted: str
    spent_formatted: str
    savings_formatted: str
    projected_formatted: str
    buddy_summary: str
    buddy_source: str
    allocation: AllocationResult
    allocation_bars: list[AllocationBarItem]
    leftover_formatted: str
    chart_payload: dict[str, object]
    reviewed_count: int
    period_mode: str = UserProfile.PeriodMode.CALENDAR_MONTH
    allocation_target_formatted: str = ""


def resolve_report_month(raw_month: str | None = None, *, today: date | None = None) -> date:
    """Parse ``YYYY-MM`` safely into a first-of-month ``date``, defaulting to current month."""
    ref_day = today or timezone.localdate()
    default_month = ref_day.replace(day=1)
    if not raw_month:
        return default_month

    cleaned = raw_month.strip()
    parts = cleaned.split("-")
    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
        year = int(parts[0])
        month = int(parts[1])
        if 2000 <= year <= 2100 and 1 <= month <= 12:
            return date(year, month, 1)
    return default_month


def _shift_month(month_start: date, delta_months: int) -> date:
    total = (month_start.year * 12 + (month_start.month - 1)) + delta_months
    year, month_zero = divmod(total, 12)
    return date(year, month_zero + 1, 1)


def _month_bounds(month_start: date) -> tuple[date, date]:
    last_day = monthrange(month_start.year, month_start.month)[1]
    return month_start, month_start.replace(day=last_day)


def _safe_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula triggers on exported CSV string cells."""
    text = str(value if value is not None else "")
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def build_monthly_report(
    user: AbstractBaseUser,
    *,
    month_start: date | None = None,
    today: date | None = None,
    period_mode: str | None = None,
) -> MonthlyReportData:
    """Aggregate real UsageEvents, MonthlyReviews, engine scores, and chart payloads."""
    ref_day = today or timezone.localdate()
    start_day, end_day = _month_bounds(month_start or ref_day.replace(day=1))
    current_month_start = ref_day.replace(day=1)
    is_current_month = start_day == current_month_start
    eval_day = min(end_day, ref_day) if start_day <= current_month_start else end_day

    profile = get_or_create_profile(user)
    role_config = get_role_config(profile.role)
    active_period_mode = (
        period_mode
        if period_mode
        in (UserProfile.PeriodMode.CALENDAR_MONTH, UserProfile.PeriodMode.BILLING_CYCLE)
        else profile.period_tracking_mode
    )

    reviews_qs = MonthlyReview.objects.filter(user=user, month=start_day)
    reviews_by_cid: dict[int, MonthlyReview] = {r.commitment_id: r for r in reviews_qs}

    event_rows = (
        UsageEvent.objects.filter(
            commitment__user=user,
            date__gte=start_day,
            date__lte=end_day,
        )
        .values("commitment_id")
        .annotate(total=Sum("count"))
    )
    events_by_cid: dict[int, int] = {
        int(row["commitment_id"]): int(row["total"] or 0) for row in event_rows
    }

    relevant_ids = set(reviews_by_cid.keys()) | set(events_by_cid.keys())
    all_confirmed = list(
        Commitment.objects.filter(user=user, confirmed=True)
        .select_related("promise_plan")
        .order_by("next_due", "merchant")
    )
    items = [
        item
        for item in all_confirmed
        if (
            item.status
            in (
                Commitment.Status.ACTIVE,
                Commitment.Status.ENDING_SOON,
                Commitment.Status.RENEWED,
            )
            or item.pk in relevant_ids
        )
    ]

    cycle_windows_by_cid: dict[int, tuple[date, date, int, int] | None] = {}
    cycle_events_by_cid: dict[int, int] = {}
    if active_period_mode == UserProfile.PeriodMode.BILLING_CYCLE:
        by_bounds: dict[tuple[date, date], list[int]] = {}
        for item in items:
            created_d = timezone.localtime(item.created_at).date() if item.created_at else None
            win = compute_cycle_window(
                item.billing_cycle,
                eval_day,
                cycle_start=item.cycle_start,
                next_due=item.next_due,
                created_date=created_d,
            )
            if win is None:
                cycle_windows_by_cid[item.pk] = None
                continue
            cycle_windows_by_cid[item.pk] = (
                win.start_date,
                win.end_date,
                win.cycle_day,
                win.cycle_length,
            )
            upper = min(ref_day, win.end_date)
            if upper >= win.start_date:
                by_bounds.setdefault((win.start_date, upper), []).append(item.pk)

        for (win_start, win_upper), cids in by_bounds.items():
            win_rows = (
                UsageEvent.objects.filter(
                    commitment_id__in=cids,
                    date__gte=win_start,
                    date__lte=win_upper,
                )
                .values("commitment_id")
                .annotate(total=Sum("count"))
            )
            for row in win_rows:
                cycle_events_by_cid[int(row["commitment_id"])] = int(row["total"] or 0)

    # Reuse ledger summaries for peer cost-per-use category baselines and preferences.
    baseline_summaries = summarize_commitments(
        all_confirmed,
        profile=profile,
        today=eval_day,
        pace_by_cycle=is_current_month,
        period_mode=active_period_mode,
    )
    baseline_by_id = {s.commitment.pk: s for s in baseline_summaries}
    pref_weights = {
        w.commitment_id: w.weight
        for w in PreferenceWeight.objects.filter(user=user, commitment__isnull=False)
    }

    total_active_spend = sum(
        (
            normalize_monthly_cost(c.amount, c.billing_cycle)
            for c in items
            if c.status != Commitment.Status.CANCELLED and c.currency == profile.currency
        ),
        Decimal("0.00"),
    )

    rows: list[MonthlyReportRow] = []
    ratios_for_optimism: list[float | None] = []
    total_spent = Decimal("0.00")
    potential_savings = Decimal("0.00")
    flagged_names: list[str] = []
    reviewed_count = 0

    for item in items:
        try:
            raw_promised: int | None = item.promise_plan.promised_uses_per_month
        except PromisePlan.DoesNotExist:
            raw_promised = None

        saved = reviews_by_cid.get(item.pk)
        saved_completed = bool(saved and (saved.verdict or saved.renew_decision))
        if saved_completed:
            reviewed_count += 1

        window_label: str | None = None
        goal_note: str | None = None
        win_info = cycle_windows_by_cid.get(item.pk)

        if active_period_mode == UserProfile.PeriodMode.BILLING_CYCLE and win_info is not None:
            win_start, win_end, win_day, win_len = win_info
            logged_uses = cycle_events_by_cid.get(item.pk, 0)
            window_label = f"{win_start.strftime('%b %d')} – {win_end.strftime('%b %d, %Y')}"
            promised = scale_promised_for_cycle(raw_promised, item.billing_cycle)
            if raw_promised is not None and promised is not None and promised != raw_promised:
                goal_note = (
                    f"Scaled to {promised} uses across your "
                    f"{item.get_billing_cycle_display().lower()} cycle ({raw_promised}/mo)."
                )
        else:
            logged_uses = events_by_cid.get(item.pk, 0)
            if (
                raw_promised is not None
                and item.cycle_start is not None
                and start_day < item.cycle_start <= end_day
            ):
                promised = prorate_calendar_month_target(
                    raw_promised,
                    start_day,
                    end_day,
                    cycle_start=item.cycle_start,
                )
                if promised is not None and promised != raw_promised:
                    goal_note = (
                        f"Started {item.cycle_start.strftime('%b %d')} — prorated to "
                        f"{promised} uses for remaining month days (full: {raw_promised}/mo)."
                    )
            else:
                promised = raw_promised

        if saved is not None and (saved_completed or saved.actual_use > logged_uses):
            actual_uses = saved.actual_use
        else:
            actual_uses = logged_uses

        utilization = compute_utilization(actual_uses, promised)
        util_pct = round(utilization * 100) if utilization is not None else None
        cost_per_use = compute_cost_per_use(item.amount, actual_uses)
        monthly_eq = normalize_monthly_cost(item.amount, item.billing_cycle)
        item_cost = monthly_eq if monthly_eq > Decimal("0.00") else item.amount

        if (
            active_period_mode == UserProfile.PeriodMode.BILLING_CYCLE
            and win_info is not None
            and not saved_completed
            and win_info[0] <= ref_day <= win_info[1]
        ):
            paced_utilization = compute_paced_utilization(
                actual_uses,
                promised,
                cycle_day=win_info[2],
                cycle_length=win_info[3],
            )
            paced_cpu = compute_paced_cost_per_use(
                item.amount,
                actual_uses,
                cycle_day=win_info[2],
                cycle_length=win_info[3],
            )
            cycle_label: str | None = f"Day {win_info[2]} of {win_info[3]}"
            has_pace = True
        else:
            cycle_progress = (
                compute_cycle_progress(
                    item.billing_cycle,
                    eval_day,
                    cycle_start=item.cycle_start,
                    next_due=item.next_due,
                    created_date=timezone.localtime(item.created_at).date()
                    if item.created_at
                    else None,
                )
                if (
                    active_period_mode == UserProfile.PeriodMode.CALENDAR_MONTH
                    and is_current_month
                    and not saved_completed
                )
                else None
            )
            if cycle_progress is not None:
                paced_utilization = compute_paced_utilization(
                    actual_uses,
                    promised,
                    cycle_day=cycle_progress.cycle_day,
                    cycle_length=cycle_progress.cycle_length,
                )
                paced_cpu = compute_paced_cost_per_use(
                    item.amount,
                    actual_uses,
                    cycle_day=cycle_progress.cycle_day,
                    cycle_length=cycle_progress.cycle_length,
                )
                cycle_label = f"Day {cycle_progress.cycle_day} of {cycle_progress.cycle_length}"
                has_pace = True
            else:
                paced_utilization = utilization
                paced_cpu = cost_per_use
                cycle_label = None
                has_pace = False

        ratios_for_optimism.append(paced_utilization)

        if item.status != Commitment.Status.CANCELLED:
            total_spent += monthly_eq

        base_summary = baseline_by_id.get(item.pk)
        rating = (
            saved.user_rating
            if saved is not None and saved.user_rating is not None
            else (base_summary.user_rating if base_summary else None)
        )
        pref_w = pref_weights.get(item.pk, base_summary.preference_weight if base_summary else 3)
        peer_costs = [
            (s.paced_cost_per_use if has_pace else s.cost_per_use)
            for s in baseline_summaries
            if s.commitment.pk != item.pk
            and s.commitment.category.strip().lower() == item.category.strip().lower()
            and s.actual_uses > 0
        ]

        applicable_budget = (
            profile.monthly_budget
            if profile.monthly_budget is not None
            and profile.monthly_budget > Decimal("0.00")
            and item.currency == profile.currency
            else None
        )

        worth = compute_worth_score(
            paced_utilization,
            paced_cpu,
            category_history_costs=peer_costs,
            currency=item.currency,
            user_rating=rating,
            role_config=role_config,
            actual_uses=actual_uses,
            monthly_cost=item_cost,
            monthly_budget=applicable_budget,
        )

        days_to_deadline = (
            (item.cancel_deadline - eval_day).days if item.cancel_deadline is not None else None
        )
        cancel_label = (
            base_summary.cancel_deadline_label
            if base_summary is not None
            else "No cancel deadline set"
        )
        item_cost_fmt = format_money(item_cost, item.currency, profile.locale)
        budget_item_fmt = (
            format_money(applicable_budget, item.currency, profile.locale)
            if applicable_budget is not None
            else None
        )
        overage_item_fmt = (
            format_money(
                max(Decimal("0.00"), item_cost - applicable_budget),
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
            monthly_cost=item_cost,
            actual_uses=actual_uses,
            cancel_deadline_label=cancel_label,
            merchant=item.merchant,
            cycle_day_label=cycle_label,
            monthly_budget=applicable_budget,
            total_active_spend=total_active_spend if item.currency == profile.currency else None,
            budget_label=budget_item_fmt,
            cost_label=item_cost_fmt,
            overage_label=overage_item_fmt,
        )

        if (
            recommendation.money_impact_kind == "saved"
            and item.status != Commitment.Status.CANCELLED
        ):
            potential_savings += recommendation.money_impact_amount
            flagged_names.append(item.merchant)

        eff_verdict = (
            saved.verdict
            if saved is not None and saved.verdict in _VALID_VERDICTS
            else worth.verdict
        )
        eff_verdict_label = (
            saved.get_verdict_display()
            if saved is not None and saved.verdict in _VALID_VERDICTS
            else worth.verdict_label
        )
        eff_verdict_tone = _VERDICT_TONES.get(eff_verdict, worth.verdict_tone)
        eff_renew = (
            saved.renew_decision
            if saved is not None and saved.renew_decision in _VALID_RENEW_DECISIONS
            else recommendation.action
        )

        rows.append(
            MonthlyReportRow(
                commitment=item,
                promised_uses=promised,
                promised_chart_value=promised if promised is not None else 0,
                actual_uses=actual_uses,
                utilization=utilization,
                utilization_pct=util_pct,
                monthly_equivalent=monthly_eq,
                amount_formatted=format_money(item.amount, item.currency, profile.locale),
                monthly_formatted=format_money(monthly_eq, item.currency, profile.locale),
                cost_per_use=cost_per_use,
                cost_per_use_formatted=format_money(cost_per_use, item.currency, profile.locale),
                worth=worth,
                recommendation=recommendation,
                saved_review=saved,
                effective_verdict=eff_verdict,
                effective_verdict_label=eff_verdict_label,
                effective_verdict_tone=eff_verdict_tone,
                effective_renew_decision=eff_renew,
                user_rating=rating,
                preference_weight=pref_w,
                saved_completed=saved_completed,
                window_label=window_label,
                goal_note=goal_note,
            )
        )

    optimism = compute_optimism_multiplier(ratios_for_optimism)
    projected_spend = max(Decimal("0.00"), total_spent - potential_savings)

    monthly_budget = profile.monthly_budget
    budget_fmt = (
        format_money(monthly_budget, profile.currency, profile.locale)
        if monthly_budget is not None
        else "Not set yet"
    )
    spent_fmt = format_money(total_spent, profile.currency, profile.locale)
    savings_fmt = format_money(potential_savings, profile.currency, profile.locale)
    projected_fmt = format_money(projected_spend, profile.currency, profile.locale)

    alloc_target = (
        monthly_budget
        if monthly_budget is not None and monthly_budget > Decimal("0.00")
        else total_spent
    )
    alloc_inputs = [
        AllocationInput(
            item_id=r.commitment.pk,
            merchant=r.commitment.merchant,
            category=r.commitment.category,
            monthly_cost=r.monthly_equivalent,
            worth_score=r.worth.worth_score,
            preference_weight=r.preference_weight,
        )
        for r in rows
        if r.commitment.billing_cycle != Commitment.BillingCycle.ONE_TIME
        and r.commitment.status != Commitment.Status.CANCELLED
    ]
    allocation = compute_budget_allocation(alloc_inputs, alloc_target)
    allocation_bars = [
        AllocationBarItem(
            merchant=share.merchant,
            seg_index=idx % 5,
            suggested_formatted=format_money(
                share.suggested_share, profile.currency, profile.locale
            ),
            pct_of_budget=share.pct_of_budget,
        )
        for idx, share in enumerate(allocation.items)
    ]
    leftover_fmt = format_money(allocation.leftover, profile.currency, profile.locale)

    month_label = start_day.strftime("%B %Y")
    if not rows:
        template_summary = (
            f"No tracked items appear in your {month_label} report yet. "
            "Add one subscription or bill whenever you want a calm monthly check."
        )
        summary_text = template_summary
        summary_source = "template_fallback"
    else:
        if potential_savings > Decimal("0.00"):
            flagged_str = ", ".join(flagged_names[:3])
            savings_clause = (
                f" Applying Cancel/Pause/Downgrade recommendations ({flagged_str}) "
                f"would free up {savings_fmt}/month."
            )
        elif (
            monthly_budget is not None
            and monthly_budget > Decimal("0.00")
            and total_spent > monthly_budget
        ):
            over_fmt = format_money(total_spent - monthly_budget, profile.currency, profile.locale)
            savings_clause = (
                f" Active spend sits {over_fmt}/month above your {budget_fmt} budget — "
                "consider raising your budget or trimming low-use plans."
            )
        else:
            savings_clause = " Everything tracked looks aligned with your budget right now."
        budget_clause = (
            f" against your {budget_fmt} target budget" if monthly_budget is not None else ""
        )
        template_summary = (
            f"You tracked {spent_fmt}/month across {len(rows)} commitment(s) in "
            f"{month_label}{budget_clause}.{savings_clause}"
        )
        facts: dict[str, object] = {
            "merchant": month_label,
            "tracked_count": len(rows),
            "monthly_spent": str(total_spent.quantize(Decimal("0.01"))),
            "monthly_budget": (
                str(monthly_budget.quantize(Decimal("0.01"))) if monthly_budget is not None else 0
            ),
            "potential_savings": str(potential_savings.quantize(Decimal("0.01"))),
            "template_message": template_summary,
        }
        mem_ctx = assemble_user_context(user)
        phrased = phrase_note(facts, user_id=user.pk, memory_context=mem_ctx)
        summary_text = phrased.note
        summary_source = phrased.source

    chart_payload: dict[str, object] = {
        "usage": {
            "labels": [r.commitment.merchant[:18] for r in rows],
            "promised": [r.promised_chart_value for r in rows],
            "actual": [r.actual_uses for r in rows],
        },
        "budget": {
            "datasetLabel": f"Monthly amount ({profile.currency})",
            "labels": ["Monthly Budget", "Tracked Spend", "After Suggested Changes"],
            "values": [
                float(monthly_budget) if monthly_budget is not None else 0.0,
                float(total_spent),
                float(projected_spend),
            ],
        },
    }

    prev_iso = _shift_month(start_day, -1).strftime("%Y-%m")
    next_month = _shift_month(start_day, 1)
    next_iso = next_month.strftime("%Y-%m")

    return MonthlyReportData(
        month_start=start_day,
        month_end=end_day,
        month_iso=start_day.strftime("%Y-%m"),
        month_label=month_label,
        prev_month_iso=prev_iso,
        next_month_iso=next_iso,
        is_future_month=start_day > current_month_start,
        profile=profile,
        role_config=role_config,
        rows=rows,
        optimism=optimism,
        monthly_budget=monthly_budget,
        total_spent=total_spent,
        potential_savings=potential_savings,
        projected_spend=projected_spend,
        budget_formatted=budget_fmt,
        spent_formatted=spent_fmt,
        savings_formatted=savings_fmt,
        projected_formatted=projected_fmt,
        buddy_summary=summary_text,
        buddy_source=summary_source,
        allocation=allocation,
        allocation_bars=allocation_bars,
        leftover_formatted=leftover_fmt,
        chart_payload=chart_payload,
        reviewed_count=reviewed_count,
        period_mode=active_period_mode,
        allocation_target_formatted=format_money(alloc_target, profile.currency, profile.locale),
    )


@transaction.atomic
def save_monthly_reviews(
    user: AbstractBaseUser,
    *,
    month_start: date,
    post_data: Mapping[str, object],
) -> int:
    """Persist month-end actual usage counts, ratings, verdicts, and renewal choices."""
    confirmed_items = list(Commitment.objects.filter(user=user, confirmed=True))
    saved_count = 0

    for item in confirmed_items:
        actual_key = f"actual_{item.pk}"
        verdict_key = f"verdict_{item.pk}"
        renew_key = f"renew_{item.pk}"
        rating_key = f"rating_{item.pk}"

        if (
            actual_key not in post_data
            and verdict_key not in post_data
            and renew_key not in post_data
        ):
            continue

        raw_actual = str(post_data.get(actual_key) or "0").strip()
        try:
            actual_val = max(0, min(60, int(raw_actual)))
        except ValueError:
            actual_val = 0

        raw_verdict = str(post_data.get(verdict_key) or "").strip()
        verdict_val = raw_verdict if raw_verdict in _VALID_VERDICTS else ""

        raw_renew = str(post_data.get(renew_key) or "").strip()
        renew_val = raw_renew if raw_renew in _VALID_RENEW_DECISIONS else ""

        raw_rating = str(post_data.get(rating_key) or "").strip()
        rating_val: int | None = None
        if raw_rating.isdigit():
            parsed_r = int(raw_rating)
            if 1 <= parsed_r <= 5:
                rating_val = parsed_r

        defaults: dict[str, object] = {
            "actual_use": actual_val,
            "verdict": verdict_val,
            "renew_decision": renew_val,
        }
        if rating_val is not None:
            defaults["user_rating"] = rating_val

        MonthlyReview.objects.update_or_create(
            user=user,
            commitment=item,
            month=month_start,
            defaults=defaults,
        )
        saved_count += 1

    return saved_count


def render_monthly_report_csv(report: MonthlyReportData) -> str:
    """Serialize a user's MonthlyReportData cleanly as a formula-safe UTF-8 CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Month",
            "Merchant",
            "Category",
            "Scope",
            "Status",
            "Billing Cycle",
            "Cycle Amount",
            "Monthly Equivalent",
            "Currency",
            "Promised Uses",
            "Actual Uses",
            "Utilization %",
            "Cost Per Use",
            "Worth Score",
            "Suggested Action",
            "User Rating (1-5)",
            "Saved Verdict",
            "Saved Renewal Decision",
        ]
    )
    for row in report.rows:
        item = row.commitment
        writer.writerow(
            [
                report.month_iso,
                _safe_csv_cell(item.merchant),
                _safe_csv_cell(item.category),
                _safe_csv_cell(item.get_personal_or_business_display()),
                _safe_csv_cell(item.get_status_display()),
                _safe_csv_cell(item.get_billing_cycle_display()),
                str(item.amount.quantize(Decimal("0.01"))),
                str(row.monthly_equivalent.quantize(Decimal("0.01"))),
                item.currency,
                "" if row.promised_uses is None else str(row.promised_uses),
                str(row.actual_uses),
                "" if row.utilization_pct is None else str(row.utilization_pct),
                str(row.cost_per_use.quantize(Decimal("0.01"))),
                f"{row.worth.worth_score:.2f}",
                _safe_csv_cell(row.recommendation.action_label),
                "" if row.user_rating is None else str(row.user_rating),
                _safe_csv_cell(row.effective_verdict_label),
                _safe_csv_cell(row.effective_renew_decision.title()),
            ]
        )
    return buf.getvalue()
