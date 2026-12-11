"""HTTP views for the Regret Ledger, promises, check-ins, and commitment actions."""

from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.models import UserProfile
from accounts.services import get_or_create_profile
from ai.services import answer_or_phrase_for_summary
from engine import get_role_config
from ledger.forms import (
    BuddyQuestionForm,
    CheckinForm,
    CommitmentForm,
    PromisePlanForm,
    RatingPreferenceForm,
)
from ledger.models import Commitment, PromisePlan
from ledger.services import (
    close_commitment,
    create_commitment_for_user,
    delete_commitment_for_user,
    delete_usage_event,
    get_upcoming_timeline,
    get_user_commitment_or_404,
    list_user_commitments,
    record_usage_checkin,
    save_allocation_preferences,
    set_commitment_preference_and_rating,
    set_promise_plan,
    summarize_commitment,
    summarize_commitments,
    summarize_user_allocation,
    summarize_user_dashboard,
    update_commitment_for_user,
)


@login_required
def commitment_list_view(request: HttpRequest) -> HttpResponse:
    """Render the signed-in user's Regret Ledger cards with status and scope filters."""
    profile = get_or_create_profile(request.user)
    role_config = get_role_config(profile.role)

    status_filter = request.GET.get("status", "all")
    if status_filter not in ("all", "active", "ending", "closed"):
        status_filter = "all"

    scope_filter = request.GET.get("scope", "all")
    if scope_filter not in ("all", "personal", "business"):
        scope_filter = "all"

    verdict_filter = request.GET.get("verdict", "all")
    if verdict_filter not in ("all", "worth_it", "okay", "regret"):
        verdict_filter = "all"

    commitments_qs = list_user_commitments(
        request.user,
        status_filter=status_filter,
        scope_filter=scope_filter,
    )
    summaries = summarize_commitments(commitments_qs, profile=profile)
    if verdict_filter != "all":
        summaries = [s for s in summaries if s.worth.verdict == verdict_filter]

    page_obj = Paginator(summaries, 12).get_page(request.GET.get("page"))
    active_params = urlencode(
        {
            k: v
            for k, v in (
                ("status", status_filter),
                ("scope", scope_filter),
                ("verdict", verdict_filter),
            )
            if v != "all"
        }
    )
    query_prefix = f"{active_params}&" if active_params else ""

    total_count = Commitment.objects.filter(user=request.user, confirmed=True).count()
    upcoming_timeline = get_upcoming_timeline(request.user, profile=profile, window_days=30)[:15]

    return render(
        request,
        "ledger/list.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "ledger",
            "profile": profile,
            "role_config": role_config,
            "summaries": page_obj.object_list,
            "page_obj": page_obj,
            "query_prefix": query_prefix,
            "status_filter": status_filter,
            "scope_filter": scope_filter,
            "verdict_filter": verdict_filter,
            "total_count": total_count,
            "upcoming_timeline": upcoming_timeline,
        },
    )


@login_required
def commitment_add_view(request: HttpRequest) -> HttpResponse:
    """Create a manual commitment; prompt recurring items for their monthly promise."""
    profile = get_or_create_profile(request.user)
    show_scope_tag = profile.role == "business"

    if request.method == "POST":
        form = CommitmentForm(request.POST, show_scope_tag=show_scope_tag)
        if form.is_valid():
            commitment = create_commitment_for_user(request.user, form.cleaned_data)
            if commitment.billing_cycle != Commitment.BillingCycle.ONE_TIME:
                return redirect("ledger:promise", pk=commitment.pk)
            messages.success(
                request,
                f"Saved {commitment.merchant} to your Regret Ledger.",
            )
            return redirect("ledger:detail", pk=commitment.pk)
    else:
        form = CommitmentForm(
            initial={
                "currency": profile.currency,
                "billing_cycle": Commitment.BillingCycle.MONTHLY,
                "status": Commitment.Status.ACTIVE,
                "personal_or_business": Commitment.ScopeTag.PERSONAL,
                "cycle_start": timezone.localdate(),
            },
            show_scope_tag=show_scope_tag,
        )

    return render(
        request,
        "ledger/form.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "ledger",
            "mode": "add",
            "form": form,
            "profile": profile,
            "commitment": None,
        },
    )


@login_required
def commitment_promise_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Ask one gentle question: how many days per month do you plan to use this?"""
    commitment = get_user_commitment_or_404(request.user, pk)
    try:
        current_goal = commitment.promise_plan.promised_uses_per_month
    except PromisePlan.DoesNotExist:
        current_goal = None

    if request.method == "POST":
        if request.POST.get("action") == "not_sure":
            set_promise_plan(commitment, None)
            messages.info(
                request,
                f"Saved {commitment.merchant} as 'Not sure yet'. You can add a goal anytime.",
            )
            return redirect("ledger:detail", pk=commitment.pk)

        form = PromisePlanForm(request.POST)
        if form.is_valid():
            promised = form.cleaned_data["promised_uses_per_month"]
            set_promise_plan(commitment, promised)
            if promised is not None:
                noun = "day" if promised == 1 else "days"
                messages.success(
                    request,
                    f"Saved your promise: {promised} {noun}/month for {commitment.merchant}.",
                )
            else:
                messages.info(
                    request,
                    f"Saved {commitment.merchant} without a fixed monthly target.",
                )
            return redirect("ledger:detail", pk=commitment.pk)
    else:
        form = PromisePlanForm(initial={"promised_uses_per_month": current_goal})

    return render(
        request,
        "ledger/promise.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "ledger",
            "commitment": commitment,
            "form": form,
            "current_goal": current_goal,
            "quick_chips": (2, 4, 8, 12, 20, 30),
        },
    )


def _recent_usage_events(commitment: Commitment):
    return commitment.usage_events.order_by("-date", "-created_at")[:12]


@login_required
def commitment_detail_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Render commitment metrics, regret-window alert, check-in buttons, and history."""
    commitment = get_user_commitment_or_404(request.user, pk)
    profile = get_or_create_profile(request.user)
    role_config = get_role_config(profile.role)
    summary = summarize_commitment(commitment, profile=profile)
    recent_events = _recent_usage_events(commitment)

    return render(
        request,
        "ledger/detail.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "ledger",
            "profile": profile,
            "role_config": role_config,
            "commitment": commitment,
            "summary": summary,
            "recent_events": recent_events,
            "surface": "detail",
        },
    )


@login_required
def commitment_edit_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Edit an existing commitment owned by the signed-in user."""
    commitment = get_user_commitment_or_404(request.user, pk)
    profile = get_or_create_profile(request.user)
    show_scope_tag = profile.role == "business"

    if request.method == "POST":
        form = CommitmentForm(
            request.POST,
            instance=commitment,
            show_scope_tag=show_scope_tag,
        )
        if form.is_valid():
            update_commitment_for_user(commitment, form.cleaned_data)
            messages.success(request, f"Updated {commitment.merchant}.")
            return redirect("ledger:detail", pk=commitment.pk)
    else:
        form = CommitmentForm(instance=commitment, show_scope_tag=show_scope_tag)

    return render(
        request,
        "ledger/form.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "ledger",
            "mode": "edit",
            "form": form,
            "profile": profile,
            "commitment": commitment,
        },
    )


@login_required
@require_POST
def commitment_checkin_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Record a one-tap Yes / No / Minus / Count / Subtract check-in via HTMX or POST."""
    commitment = get_user_commitment_or_404(request.user, pk)
    profile = get_or_create_profile(request.user)
    raw_surface = request.POST.get("surface", "detail")
    surface = raw_surface if raw_surface in ("dashboard", "ledger_card") else "detail"

    form = CheckinForm(request.POST)
    if form.is_valid():
        _, feedback_message = record_usage_checkin(
            request.user,
            commitment,
            choice=form.cleaned_data["choice"],
            count=form.cleaned_data["count"] or 1,
        )
    else:
        feedback_message = "Please enter a valid number of uses between 1 and 60."

    summary = summarize_commitment(commitment, profile=profile)
    recent_events = _recent_usage_events(commitment)

    if request.headers.get("HX-Request") == "true":
        if surface == "ledger_card":
            return render(
                request,
                "ledger/partials/ledger_item_card.html",
                {
                    "s": summary,
                    "role_config": get_role_config(profile.role),
                    "feedback_message": feedback_message,
                },
            )
        dashboard = summarize_user_dashboard(request.user) if surface == "dashboard" else None
        return render(
            request,
            "ledger/partials/checkin_htmx_response.html",
            {
                "summary": summary,
                "commitment": commitment,
                "feedback_message": feedback_message,
                "surface": surface,
                "recent_events": recent_events,
                "dashboard": dashboard,
            },
        )

    messages.info(request, feedback_message)
    if surface == "dashboard":
        return redirect("home")
    if surface == "ledger_card":
        return redirect("ledger:list")
    return redirect("ledger:detail", pk=commitment.pk)


@login_required
@require_POST
def commitment_delete_usage_event_view(
    request: HttpRequest,
    pk: int,
    event_id: int,
) -> HttpResponse:
    """Delete a mistaken UsageEvent row scoped strictly to request.user and commitment."""
    commitment = get_user_commitment_or_404(request.user, pk)
    profile = get_or_create_profile(request.user)
    _, feedback_message = delete_usage_event(request.user, commitment, event_id)

    summary = summarize_commitment(commitment, profile=profile)
    recent_events = _recent_usage_events(commitment)

    if request.headers.get("HX-Request") == "true":
        return render(
            request,
            "ledger/partials/checkin_htmx_response.html",
            {
                "summary": summary,
                "commitment": commitment,
                "feedback_message": feedback_message,
                "history_feedback_message": feedback_message,
                "surface": "detail",
                "recent_events": recent_events,
                "history_primary": True,
            },
        )

    messages.info(request, feedback_message)
    return redirect("ledger:detail", pk=commitment.pk)


@login_required
@require_POST
def commitment_close_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Mark a commitment Cancelled or Renewed explicitly from its detail screen."""
    commitment = get_user_commitment_or_404(request.user, pk)
    target_status = request.POST.get("status", Commitment.Status.CANCELLED)

    if target_status not in (
        Commitment.Status.CANCELLED,
        Commitment.Status.RENEWED,
    ):
        return HttpResponseBadRequest("Invalid closing status.")

    close_commitment(commitment, new_status=target_status)
    if target_status == Commitment.Status.CANCELLED:
        messages.success(
            request,
            f"Marked {commitment.merchant} as Cancelled. Glad you made a calm call.",
        )
    else:
        messages.success(
            request,
            f"Marked {commitment.merchant} as Renewed.",
        )
    return redirect("ledger:detail", pk=commitment.pk)


@login_required
@require_POST
def commitment_delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Permanently delete a commitment owned strictly by request.user."""
    merchant = delete_commitment_for_user(request.user, pk)
    messages.success(request, f"Deleted {merchant} from your ledger.")
    return redirect("ledger:list")


@login_required
@require_POST
def commitment_period_mode_view(request: HttpRequest) -> HttpResponse:
    """Switch how tracking windows divide periods (calendar month vs billing cycle)."""
    profile = get_or_create_profile(request.user)
    raw_mode = request.POST.get("period_tracking_mode", "")
    if raw_mode in (
        UserProfile.PeriodMode.CALENDAR_MONTH,
        UserProfile.PeriodMode.BILLING_CYCLE,
    ):
        profile.period_tracking_mode = raw_mode
        profile.save(update_fields=["period_tracking_mode", "updated_at"])
        label = (
            "by subscription cycle start date"
            if raw_mode == UserProfile.PeriodMode.BILLING_CYCLE
            else "by calendar month"
        )
        messages.info(request, f"Updated tracking window calculation ({label}).")

    next_url = request.POST.get("next", "")
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect("ledger:list")


@login_required
@require_POST
def commitment_rate_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Save optional importance weight (1-5) and 'was it worth it?' rating (1-5)."""
    commitment = get_user_commitment_or_404(request.user, pk)
    profile = get_or_create_profile(request.user)
    form = RatingPreferenceForm(request.POST)

    if form.is_valid():
        weight = form.cleaned_data.get("preference_weight")
        rating = form.cleaned_data.get("user_rating")
        if weight is not None or rating is not None:
            set_commitment_preference_and_rating(
                request.user,
                commitment,
                preference_weight=weight,
                user_rating=rating,
            )
            rating_status = f"Saved your feedback for {commitment.merchant}."
        else:
            rating_status = "No rating change submitted."
    else:
        rating_status = "Choose a rating between 1 and 5."

    summary = summarize_commitment(commitment, profile=profile)
    if request.headers.get("HX-Request") == "true":
        return render(
            request,
            "ledger/partials/detail_worth_htmx_response.html",
            {
                "commitment": commitment,
                "summary": summary,
                "rating_status": rating_status,
            },
        )

    messages.info(request, rating_status)
    return redirect("ledger:detail", pk=commitment.pk)


@login_required
@require_POST
def commitment_note_reply_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Answer one scoped item question or tap-reply via AI gateway (with template fallback)."""
    commitment = get_user_commitment_or_404(request.user, pk)
    profile = get_or_create_profile(request.user)
    summary = summarize_commitment(commitment, profile=profile)

    form = BuddyQuestionForm(request.POST)
    buddy_reply: str | None = None
    if form.is_valid():
        q = form.resolved_question()
        if q:
            phrased = answer_or_phrase_for_summary(request.user, summary, question=q)
            buddy_reply = phrased.note

    if request.headers.get("HX-Request") == "true":
        return render(
            request,
            "ledger/partials/buddy_note_card.html",
            {
                "commitment": commitment,
                "summary": summary,
                "buddy_reply": buddy_reply,
            },
        )

    if buddy_reply:
        messages.info(request, buddy_reply)
    return redirect("ledger:detail", pk=commitment.pk)


def _parse_decimal_param(raw: str | None) -> Decimal | None:
    if not raw:
        return None
    try:
        val = Decimal(raw.strip())
    except (InvalidOperation, ValueError):
        return None
    if val < Decimal("0"):
        return Decimal("0.00")
    return val


@login_required
def allocation_view(request: HttpRequest) -> HttpResponse:
    """Display and persist discretionary budget allocation weights (1-5) for user."""
    if request.method == "POST":
        weights_by_id: dict[int, int] = {}
        for key, value in request.POST.items():
            if key.startswith("weight_"):
                suffix = key.removeprefix("weight_")
                if suffix.isdigit():
                    try:
                        weights_by_id[int(suffix)] = max(1, min(5, int(value)))
                    except ValueError:
                        continue
        if weights_by_id:
            save_allocation_preferences(request.user, weights_by_id=weights_by_id)
            messages.success(
                request,
                "Saved your importance ratings. Your budget split stays updated across screens.",
            )

        budget_raw = request.POST.get("discretionary_budget", "").strip()
        target_url = reverse("ledger:allocation")
        parsed_budget = _parse_decimal_param(budget_raw)
        if parsed_budget is not None:
            target_url = f"{target_url}?budget={parsed_budget}"
        return redirect(target_url)

    custom_budget = _parse_decimal_param(request.GET.get("budget"))
    data = summarize_user_allocation(request.user, discretionary_budget=custom_budget)
    return render(
        request,
        "ledger/allocation.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "allocation",
            "profile": data.profile,
            "data": data,
        },
    )
