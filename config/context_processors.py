"""Context processors exposing safe app configuration to templates."""

from django.conf import settings
from django.http import HttpRequest

from notifications.models import Notification


def app_settings(request: HttpRequest) -> dict[str, object]:
    """Return global app branding, safe public feature flags, and unread alert count."""
    unread_count = 0
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        cached = getattr(request, "_unread_notifications_count", None)
        if isinstance(cached, int):
            unread_count = cached
        else:
            unread_count = Notification.objects.filter(user=user, read_at__isnull=True).count()
            request._unread_notifications_count = unread_count  # type: ignore[attr-defined]
    demo_ready = bool(
        getattr(settings, "DEMO_LOGIN_ENABLED", False)
        and str(getattr(settings, "DEMO_LOGIN_PASSWORD", "") or "").strip()
    )
    return {
        "APP_NAME": settings.APP_NAME,
        "AI_ENABLED": settings.AI_ENABLED,
        "GMAIL_ENABLED": settings.GMAIL_ENABLED,
        "GOOGLE_OAUTH_CONFIGURED": settings.GOOGLE_OAUTH_CONFIGURED,
        "DEMO_LOGIN_READY": demo_ready,
        "DEBUG": settings.DEBUG,
        "UNREAD_NOTIFICATIONS_COUNT": unread_count,
    }
