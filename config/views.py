"""Views for Phase 0 health/favicon and Phase 1 clickable UI skin."""

import logging

from django.conf import settings
from django.db import connection
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.forms import DevLoginForm
from accounts.services import get_or_create_profile
from config.skin_data import (
    SAMPLE_MEMORY_NOTES,
    SAMPLE_USER,
    compute_sample_allocation,
    format_inr,
    get_commitment,
    get_commitments,
    get_queue_items,
    get_upcoming_items,
)
from ledger.services import summarize_user_dashboard


def home_view(request: HttpRequest) -> HttpResponse:
    """Render the signed-in dashboard or welcome landing screen for visitors."""
    if not request.user.is_authenticated:
        return render(
            request,
            "accounts/welcome.html",
            {
                "app_name": settings.APP_NAME,
                "active_nav": "dashboard",
                "dev_form": DevLoginForm() if settings.DEBUG else None,
            },
        )

    profile = get_or_create_profile(request.user)
    purposes = set(profile.purposes or [])
    dashboard = summarize_user_dashboard(request.user)
    return render(
        request,
        "accounts/dashboard.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "dashboard",
            "profile": profile,
            "budget_label": dashboard.budget_label,
            "dashboard": dashboard,
            "surface": "dashboard",
            "show_track": not purposes or "track" in purposes,
            "show_worth": not purposes or "worth" in purposes,
            "show_advice": not purposes or "advice" in purposes,
        },
    )


def skin_dashboard_view(request: HttpRequest) -> HttpResponse:
    """Render the Phase 1 Dashboard screen with sample data."""
    commitments = get_commitments()
    urgent_items = [c for c in commitments if (c["days_to_deadline"] or 99) <= 7]
    checkin_target = commitments[1]  # IronCore Neighborhood Gym
    context = {
        "app_name": settings.APP_NAME,
        "active_nav": "dashboard",
        "user_profile": SAMPLE_USER,
        "urgent_items": urgent_items,
        "checkin_item": checkin_target,
        "checkin_status": "",
        "upcoming_items": get_upcoming_items(),
        "queue_count": len(SAMPLE_QUEUE_ITEMS_LIST := get_queue_items()),
        "total_monthly_formatted": format_inr(sum(c["amount"] for c in commitments)),
        "queue_items": SAMPLE_QUEUE_ITEMS_LIST,
    }
    return render(request, "skin/dashboard.html", context)


def skin_onboarding_view(request: HttpRequest) -> HttpResponse:
    """Render the clickable single-question onboarding skin."""
    return render(
        request,
        "skin/onboarding.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "onboarding",
            "budget_chips": [
                {"value": 5000, "label": format_inr(5000)},
                {"value": 10000, "label": format_inr(10000)},
                {"value": 15000, "label": format_inr(15000)},
                {"value": 25000, "label": format_inr(25000)},
            ],
        },
    )


def skin_ledger_view(request: HttpRequest) -> HttpResponse:
    """Render the Regret Ledger core screen with sample commitments and filter chips."""
    active_filter = request.GET.get("filter", "all")
    show_empty = request.GET.get("empty") == "1"
    all_items = get_commitments()

    if show_empty:
        items = []
    elif active_filter == "ending":
        items = [c for c in all_items if c["status"] == "Ending soon"]
    elif active_filter == "worth":
        items = [c for c in all_items if c["verdict_tone"] == "good"]
    elif active_filter == "regret":
        items = [c for c in all_items if c["verdict_tone"] == "regret"]
    else:
        active_filter = "all"
        items = all_items

    return render(
        request,
        "skin/ledger.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "ledger",
            "active_filter": active_filter,
            "show_empty": show_empty,
            "items": items,
            "total_count": len(all_items),
        },
    )


def skin_detail_view(request: HttpRequest, slug: str) -> HttpResponse:
    """Render a single commitment detail view from sample data."""
    item = get_commitment(slug)
    if item is None:
        raise Http404("Sample commitment not found.")
    return render(
        request,
        "skin/detail.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "ledger",
            "item": item,
        },
    )


@require_POST
def skin_checkin_view(request: HttpRequest, slug: str) -> HttpResponse:
    """Handle Phase 1 one-tap check-in sample updates via HTMX or standard POST."""
    item = get_commitment(slug)
    if item is None:
        raise Http404("Sample commitment not found.")

    choice = request.POST.get("choice", "yes")
    actual = int(item["actual_uses"])
    if choice == "yes":
        actual += 1
        message = f"Nice — logged another session ({actual} of {item['promised_uses']} days)."
    elif choice == "no":
        message = "Thanks for checking in. Still no guilt — we'll keep tracking calmly."
    else:
        message = f"Check-in recorded ({actual} uses this month)."

    updated = dict(item)
    updated["actual_uses"] = actual
    updated["utilization_pct"] = min(150, round((actual / item["promised_uses"]) * 100))

    if request.headers.get("HX-Request") == "true":
        return render(
            request,
            "skin/partials/checkin_card.html",
            {"checkin_item": updated, "checkin_status": message},
        )
    return redirect("home")


def skin_queue_view(request: HttpRequest) -> HttpResponse:
    """Render the 'Check these' review queue and paste-a-receipt preview."""
    return render(
        request,
        "skin/queue.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "queue",
            "queue_items": get_queue_items(),
        },
    )


@require_POST
def skin_queue_action_view(request: HttpRequest, item_id: str) -> HttpResponse:
    """Handle Confirm / Edit / Not mine sample actions via HTMX or standard POST."""
    queue_items = {q["item_id"]: q for q in get_queue_items()}
    item = queue_items.get(item_id)
    if item is None:
        raise Http404("Sample queue item not found.")

    action = request.POST.get("action", "confirm")
    if action == "dismiss":
        outcome = "dismissed"
        note = f"Marked {item['merchant']} as not yours. Excluded from your ledger."
    elif action == "edit":
        outcome = "edited"
        note = f"Saved edited details for {item['merchant']} (Phase 1 preview)."
    else:
        outcome = "confirmed"
        note = f"Confirmed {item['merchant']} — next prompt would ask your monthly use goal."

    if request.headers.get("HX-Request") == "true":
        return render(
            request,
            "skin/partials/queue_item.html",
            {"q": item, "outcome": outcome, "outcome_note": note},
        )
    return redirect("skin_queue")


def skin_allocation_view(request: HttpRequest) -> HttpResponse:
    """Render the interactive budget allocation screen with live sliders."""
    allocation = compute_sample_allocation(int(SAMPLE_USER["discretionary_budget"]))
    return render(
        request,
        "skin/allocation.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "allocation",
            "allocation": allocation,
            "user_profile": SAMPLE_USER,
        },
    )


def skin_report_view(request: HttpRequest) -> HttpResponse:
    """Render the monthly report screen with Chart.js visuals and month-end inputs."""
    commitments = get_commitments()
    total_spent = sum(c["amount"] for c in commitments)
    monthly_budget = int(SAMPLE_USER["monthly_budget"])
    potential_savings = (
        sum(c["amount"] for c in commitments if c["recommendation"] in ("Cancel", "Pause")) + 350
    )

    chart_payload = {
        "usage": {
            "labels": [c["merchant"].split()[0] for c in commitments],
            "promised": [c["promised_uses"] for c in commitments],
            "actual": [c["actual_uses"] for c in commitments],
        },
        "budget": {
            "labels": ["Monthly Budget", "Tracked Commitments", "If Recommendations Applied"],
            "values": [monthly_budget, total_spent, max(0, total_spent - potential_savings)],
        },
    }
    allocation = compute_sample_allocation(int(SAMPLE_USER["discretionary_budget"]))

    return render(
        request,
        "skin/report.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "report",
            "month_label": "November 2026",
            "user_profile": SAMPLE_USER,
            "commitments": commitments,
            "budget_formatted": format_inr(monthly_budget),
            "spent_formatted": format_inr(total_spent),
            "savings_formatted": format_inr(potential_savings),
            "chart_payload": chart_payload,
            "allocation": allocation,
        },
    )


def skin_settings_view(request: HttpRequest) -> HttpResponse:
    """Render the user settings, memory preview, and privacy controls screen."""
    return render(
        request,
        "skin/settings.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "settings",
            "user_profile": SAMPLE_USER,
            "memory_notes": SAMPLE_MEMORY_NOTES,
        },
    )


_DEFAULT_LOGGER = logging.getLogger(__name__)


def health_view(request: HttpRequest) -> JsonResponse:
    """Verify database connectivity and return a minimal JSON health payload."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:  # noqa: BLE001 - report 503 cleanly without leaking DB error details
        _DEFAULT_LOGGER.exception("healthcheck_db_failed")
        return JsonResponse(
            {"status": "error", "detail": "Database unavailable."},
            status=503,
        )
    return JsonResponse(
        {
            "status": "ok",
            "app": settings.APP_NAME,
            "ai_enabled": settings.AI_ENABLED,
            "gmail_enabled": settings.GMAIL_ENABLED,
        }
    )


def favicon_view(request: HttpRequest) -> HttpResponse:
    """Serve the bundled PNG or SVG favicon cleanly for /favicon.ico requests."""
    png_path = settings.BASE_DIR / "static" / "img" / "favicon-32.png"
    if png_path.is_file():
        return HttpResponse(
            png_path.read_bytes(),
            content_type="image/png",
            status=200,
        )
    svg_path = settings.BASE_DIR / "static" / "img" / "favicon.svg"
    if svg_path.is_file():
        return HttpResponse(
            svg_path.read_bytes(),
            content_type="image/svg+xml",
            status=200,
        )
    return HttpResponse(status=204)
