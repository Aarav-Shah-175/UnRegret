"""HTTP views for the calm in-app notifications inbox."""

from __future__ import annotations

import logging
import secrets
from dataclasses import asdict

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from accounts.services import get_or_create_profile
from config.ratelimit import allow_rate_limited_request, client_ip_key
from notifications.services import (
    get_unread_notification_count,
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    run_scheduled_jobs,
)

logger = logging.getLogger(__name__)


@login_required
def notifications_inbox_view(request: HttpRequest) -> HttpResponse:
    """Display paginated unread and recent in-app reminders scoped to request.user."""
    profile = get_or_create_profile(request.user)
    notif_qs = list_user_notifications(request.user, limit=None)
    page_obj = Paginator(notif_qs, 20).get_page(request.GET.get("page"))
    unread_count = get_unread_notification_count(request.user)
    request._unread_notifications_count = unread_count  # type: ignore[attr-defined]

    return render(
        request,
        "notifications/inbox.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "notifications",
            "profile": profile,
            "notifications": page_obj.object_list,
            "page_obj": page_obj,
            "unread_count": unread_count,
        },
    )


@login_required
@require_POST
def notification_mark_read_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Mark one user-owned notification as read (supports HTMX and standard POST)."""
    notif = mark_notification_read(request.user, pk)
    if request.headers.get("HX-Request") == "true":
        unread_count = get_unread_notification_count(request.user)
        return render(
            request,
            "notifications/partials/notification_item.html",
            {
                "item": notif,
                "unread_count": unread_count,
                "oob_badge": True,
            },
        )
    return redirect("notifications:inbox")


@login_required
@require_POST
def notification_mark_all_read_view(request: HttpRequest) -> HttpResponse:
    """Mark every unread notification owned by request.user as read."""
    updated = mark_all_notifications_read(request.user)
    if updated:
        messages.success(request, f"Marked {updated} notification(s) as read.")
    else:
        messages.info(request, "All caught up — no unread notifications left.")
    return redirect("notifications:inbox")


def _extract_scheduler_token(request: HttpRequest) -> str:
    """Read token from X-Scheduler-Token or Authorization: Bearer header."""
    header_token = request.headers.get("X-Scheduler-Token", "").strip()
    if header_token:
        return header_token
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return ""


@csrf_exempt
@require_POST
def notification_cron_view(request: HttpRequest) -> HttpResponse:
    """Optional token-authenticated webhook triggering run_scheduled_jobs on free hosts."""
    expected_token = str(getattr(settings, "SCHEDULER_TOKEN", "") or "").strip()
    if not expected_token:
        return HttpResponse(status=404)

    allowed, retry_after = allow_rate_limited_request(
        "cron",
        f"ip:{client_ip_key(request)}",
        limit=10,
    )
    if not allowed:
        response = JsonResponse(
            {"detail": "Too many scheduler requests. Please wait a minute."},
            status=429,
        )
        response["Retry-After"] = str(retry_after)
        return response

    provided_token = _extract_scheduler_token(request)
    if not provided_token or not secrets.compare_digest(
        provided_token.encode("utf-8"),
        expected_token.encode("utf-8"),
    ):
        return JsonResponse({"detail": "Invalid scheduler token."}, status=403)

    try:
        report = run_scheduled_jobs()
    except Exception:  # noqa: BLE001 - return clean JSON 500 without leaking traceback
        logger.exception("notification_cron_failed")
        return JsonResponse(
            {"status": "error", "detail": "Scheduled job execution failed."},
            status=500,
        )
    return JsonResponse({"status": "ok", **asdict(report)})
