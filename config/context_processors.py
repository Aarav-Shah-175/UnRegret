"""Context processors exposing safe app configuration to templates."""

from django.conf import settings
from django.http import HttpRequest
from django.templatetags.static import static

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
    og_path = static("img/og-preview.png")
    try:
        og_image_url = request.build_absolute_uri(og_path)
    except Exception:  # noqa: BLE001
        og_image_url = og_path
    return {
        "APP_NAME": settings.APP_NAME,
        "APP_OPERATOR_NAME": getattr(settings, "APP_OPERATOR_NAME", "Aarav Shah"),
        "SUPPORT_EMAIL": getattr(settings, "SUPPORT_EMAIL", "support@unregret.app"),
        "LEGAL_EFFECTIVE_DATE": getattr(settings, "LEGAL_EFFECTIVE_DATE", "December 10, 2026"),
        "OG_IMAGE_URL": og_image_url,
        "AI_ENABLED": settings.AI_ENABLED,
        "GMAIL_ENABLED": settings.GMAIL_ENABLED,
        "GOOGLE_OAUTH_CONFIGURED": settings.GOOGLE_OAUTH_CONFIGURED,
        "DEMO_LOGIN_READY": demo_ready,
        "DEBUG": settings.DEBUG,
        "UNREAD_NOTIFICATIONS_COUNT": unread_count,
    }
