"""Context processors exposing safe app configuration to templates."""

from django.conf import settings
from django.http import HttpRequest

from notifications.models import Notification


def app_settings(request: HttpRequest) -> dict[str, object]:
    """Return global app branding, safe public feature flags, and unread alert count."""
    unread_count = 0
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        unread_count = Notification.objects.filter(user=user, read_at__isnull=True).count()
    return {
        "APP_NAME": settings.APP_NAME,
        "AI_ENABLED": settings.AI_ENABLED,
        "GMAIL_ENABLED": settings.GMAIL_ENABLED,
        "GOOGLE_OAUTH_CONFIGURED": settings.GOOGLE_OAUTH_CONFIGURED,
        "DEBUG": settings.DEBUG,
        "UNREAD_NOTIFICATIONS_COUNT": unread_count,
    }
