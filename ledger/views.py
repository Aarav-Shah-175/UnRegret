"""HTTP views for the Regret Ledger, promises, check-ins, and commitment actions."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.services import get_or_create_profile
from engine import get_role_config
from ledger.forms import CheckinForm, CommitmentForm, PromisePlanForm
from ledger.models import Commitment, PromisePlan
from ledger.services import (
    close_commitment,
    create_commitment_for_user,
    get_upcoming_timeline,
    get_user_commitment_or_404,
    list_user_commitments,
    record_usage_checkin,
    set_promise_plan,
    summarize_commitment,
    summarize_commitments,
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

    commitments_qs = list_user_commitments(
        request.user,
        status_filter=status_filter,
        scope_filter=scope_filter,
    )
    summaries = summarize_commitments(commitments_qs, profile=profile)
    total_count = Commitment.objects.filter(user=request.user, confirmed=True).count()
    upcoming_timeline = get_upcoming_timeline(request.user, profile=profile, window_days=30)

    return render(
        request,
        "ledger/list.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "ledger",
            "profile": profile,
            "role_config": role_config,
            "summaries": summaries,
            "status_filter": status_filter,
            "scope_filter": scope_filter,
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


@login_required
def commitment_detail_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Render commitment metrics, regret-window alert, check-in buttons, and history."""
    commitment = get_user_commitment_or_404(request.user, pk)
    profile = get_or_create_profile(request.user)
    role_config = get_role_config(profile.role)
    summary = summarize_commitment(commitment, profile=profile)
    recent_events = commitment.usage_events.order_by("-date", "-created_at")[:12]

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
    """Record a one-tap Yes / No / Count usage check-in via HTMX or regular POST."""
    commitment = get_user_commitment_or_404(request.user, pk)
    profile = get_or_create_profile(request.user)
    surface = "dashboard" if request.POST.get("surface") == "dashboard" else "detail"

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
    recent_events = commitment.usage_events.order_by("-date", "-created_at")[:12]

    if request.headers.get("HX-Request") == "true":
        dashboard = summarize_user_dashboard(request.user) if surface == "dashboard" else None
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
