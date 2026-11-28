"""HTTP views for the calm in-app notifications inbox."""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.services import get_or_create_profile
from notifications.services import (
    get_unread_notification_count,
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)


@login_required
def notifications_inbox_view(request: HttpRequest) -> HttpResponse:
    """Display unread and recent in-app reminders scoped to request.user."""
    profile = get_or_create_profile(request.user)
    items = list(list_user_notifications(request.user))
    unread_count = get_unread_notification_count(request.user)

    return render(
        request,
        "notifications/inbox.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "notifications",
            "profile": profile,
            "notifications": items,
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
