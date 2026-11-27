"""Base views for project health and Phase 0 placeholder."""

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render


def home_view(request: HttpRequest) -> HttpResponse:
    """Render the Phase 0 setup verification landing page."""
    context = {
        "app_name": settings.APP_NAME,
        "ai_enabled": settings.AI_ENABLED,
        "gmail_enabled": settings.GMAIL_ENABLED,
    }
    return render(request, "home.html", context)


def health_view(request: HttpRequest) -> JsonResponse:
    """Return a minimal JSON health payload without sensitive data."""
    return JsonResponse(
        {
            "status": "ok",
            "app": settings.APP_NAME,
            "ai_enabled": settings.AI_ENABLED,
            "gmail_enabled": settings.GMAIL_ENABLED,
        }
    )


def favicon_view(request: HttpRequest) -> HttpResponse:
    """Serve an empty 204 response for legacy /favicon.ico requests."""
    return HttpResponse(status=204)
