"""Lightweight cache-backed HTTP rate limiting for auth and AI endpoints."""

from __future__ import annotations

import hashlib
import re

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.deprecation import MiddlewareMixin

_AUTH_POST_PATHS = frozenset(
    {
        "/accounts/login/",
        "/accounts/dev-login/",
        "/accounts/google/login/",
        "/settings/delete-data/",
        "/gmail/start/",
    }
)
_AI_EXACT_POST_PATHS = frozenset(
    {
        "/check/paste/",
        "/memory/summarize/",
    }
)
_AI_NOTE_REPLY_RE = re.compile(r"^/ledger/\d+/note-reply/$")


def client_ip_key(request: HttpRequest) -> str:
    """Identify the direct peer IP without trusting spoofable forwarding headers."""
    return str(request.META.get("REMOTE_ADDR") or "unknown").strip() or "unknown"


def allow_rate_limited_request(
    bucket: str,
    identifier: str,
    *,
    limit: int,
    window_seconds: int = 60,
) -> tuple[bool, int]:
    """Increment fixed-window counter cleanly in cache and return ``(allowed, retry_after)``."""
    safe_limit = max(1, int(limit))
    minute_bucket = timezone.now().strftime("%Y%m%d%H%M")
    digest = hashlib.sha256(identifier.encode("utf-8")).hexdigest()[:24]
    cache_key = f"rl:{bucket}:{minute_bucket}:{digest}"
    current = int(cache.get(cache_key, 0) or 0)
    if current >= safe_limit:
        return False, window_seconds
    cache.set(cache_key, current + 1, timeout=window_seconds * 2)
    return True, 0


class RateLimitMiddleware(MiddlewareMixin):
    """Enforce calm per-minute POST throttling on authentication and AI endpoints."""

    def process_request(self, request: HttpRequest) -> HttpResponse | None:
        """Throttle auth & AI HTTP POST endpoints cleanly without touching static or GET views."""
        if request.method != "POST":
            return None

        path = request.path
        if path in _AUTH_POST_PATHS:
            limit = int(getattr(settings, "AUTH_RATE_LIMIT_RPM", 20))
            allowed, retry_after = allow_rate_limited_request(
                "auth",
                f"ip:{client_ip_key(request)}",
                limit=limit,
            )
            if not allowed:
                return _rate_limit_response(
                    request,
                    scope="sign-in and account security",
                    retry_after=retry_after,
                )

        if path in _AI_EXACT_POST_PATHS or _AI_NOTE_REPLY_RE.match(path):
            user = getattr(request, "user", None)
            actor = (
                f"user:{user.pk}"
                if user is not None and user.is_authenticated
                else f"ip:{client_ip_key(request)}"
            )
            limit = int(getattr(settings, "AI_HTTP_RPM_LIMIT", 15))
            allowed, retry_after = allow_rate_limited_request(
                "ai_http",
                actor,
                limit=limit,
            )
            if not allowed:
                return _rate_limit_response(
                    request,
                    scope="AI receipt extraction and notes",
                    retry_after=retry_after,
                )

        return None


def _rate_limit_response(
    request: HttpRequest,
    *,
    scope: str,
    retry_after: int,
) -> HttpResponse:
    response = render(
        request,
        "429.html",
        {
            "app_name": getattr(settings, "APP_NAME", "UnRegret"),
            "scope": scope,
            "retry_after": retry_after,
        },
        status=429,
    )
    response["Retry-After"] = str(retry_after)
    return response
