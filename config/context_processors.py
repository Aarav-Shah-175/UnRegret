"""Context processors exposing safe app configuration to templates."""

from django.conf import settings
from django.http import HttpRequest


def app_settings(request: HttpRequest) -> dict[str, object]:
    """Return global app branding and safe public feature flags for templates."""
    return {
        "APP_NAME": settings.APP_NAME,
        "AI_ENABLED": settings.AI_ENABLED,
        "GMAIL_ENABLED": settings.GMAIL_ENABLED,
        "GOOGLE_OAUTH_CONFIGURED": settings.GOOGLE_OAUTH_CONFIGURED,
        "DEBUG": settings.DEBUG,
    }
