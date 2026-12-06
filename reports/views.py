"""HTTP views for the real monthly report, month-end reviews, and CSV export."""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.models import UserProfile
from accounts.services import get_or_create_profile
from reports.models import MonthlyReview
from reports.services import (
    build_monthly_report,
    render_monthly_report_csv,
    resolve_report_month,
    save_monthly_reviews,
)


def _resolve_period_mode(request: HttpRequest, user_mode: str) -> str:
    raw = (request.GET.get("period") or request.POST.get("period") or "").strip().lower()
    if raw in ("cycle", UserProfile.PeriodMode.BILLING_CYCLE):
        return UserProfile.PeriodMode.BILLING_CYCLE
    if raw in ("calendar", UserProfile.PeriodMode.CALENDAR_MONTH):
        return UserProfile.PeriodMode.CALENDAR_MONTH
    return user_mode


@login_required
def monthly_report_view(request: HttpRequest) -> HttpResponse:
    """Render and persist the signed-in user's monthly worthiness & verdict report."""
    profile = get_or_create_profile(request.user)
    period_mode = _resolve_period_mode(request, profile.period_tracking_mode)
    month_start = resolve_report_month(
        request.GET.get("month") or request.POST.get("month"),
    )

    if request.method == "POST":
        updated = save_monthly_reviews(
            request.user,
            month_start=month_start,
            post_data=request.POST,
        )
        if updated:
            messages.success(
                request,
                f"Saved month-end check for {updated} commitment(s).",
            )
        else:
            messages.info(request, "No active commitments to update for this month.")
        raw_explicit_period = request.GET.get("period") or request.POST.get("period")
        period_suffix = f"&period={raw_explicit_period}" if raw_explicit_period else ""
        target = f"{reverse('reports:monthly')}?month={month_start:%Y-%m}{period_suffix}"
        return redirect(target)

    report = build_monthly_report(
        request.user,
        month_start=month_start,
        period_mode=period_mode,
    )
    return render(
        request,
        "reports/monthly.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "report",
            "report": report,
            "verdict_choices": MonthlyReview.Verdict.choices,
            "renew_choices": MonthlyReview.RenewDecision.choices,
        },
    )


@login_required
def monthly_report_csv_view(request: HttpRequest) -> HttpResponse:
    """Download the signed-in user's monthly report as a clean UTF-8 CSV file."""
    profile = get_or_create_profile(request.user)
    period_mode = _resolve_period_mode(request, profile.period_tracking_mode)
    month_start = resolve_report_month(request.GET.get("month"))
    report = build_monthly_report(
        request.user,
        month_start=month_start,
        period_mode=period_mode,
    )
    csv_body = render_monthly_report_csv(report)
    response = HttpResponse(csv_body, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="unregret-report-{report.month_iso}.csv"'
    )
    return response
