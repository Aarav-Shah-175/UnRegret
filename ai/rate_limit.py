"""Free-tier protection: per-user rate limits, global token budgets, and caching."""

from __future__ import annotations

import hashlib
import json

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone


def _day_stamp() -> str:
    return timezone.localdate().isoformat()


def _minute_stamp() -> str:
    return timezone.now().strftime("%Y%m%d%H%M")


def check_and_reserve_quota(
    user_id: int | None,
    *,
    estimated_tokens: int = 800,
) -> tuple[bool, str]:
    """Check per-user RPM/daily caps and global daily token budget atomically."""
    day = _day_stamp()
    minute = _minute_stamp()

    global_key = f"ai:global_tokens:{day}"
    global_used = int(cache.get(global_key, 0) or 0)
    if global_used + estimated_tokens > int(settings.AI_GLOBAL_DAILY_TOKEN_BUDGET):
        return False, "global_token_budget_exceeded"

    if user_id is not None:
        rpm_key = f"ai:rpm:{user_id}:{minute}"
        rpm_used = int(cache.get(rpm_key, 0) or 0)
        if rpm_used >= int(settings.AI_USER_RPM_LIMIT):
            return False, "user_rpm_limit_exceeded"

        daily_key = f"ai:daily:{user_id}:{day}"
        daily_used = int(cache.get(daily_key, 0) or 0)
        if daily_used >= int(settings.AI_USER_DAILY_LIMIT):
            return False, "user_daily_limit_exceeded"

        cache.set(rpm_key, rpm_used + 1, timeout=120)
        cache.set(daily_key, daily_used + 1, timeout=86400)

    cache.set(global_key, global_used + estimated_tokens, timeout=86400)
    return True, "ok"


def record_token_usage(*, delta_tokens: int) -> None:
    """Adjust daily global token counter after seeing actual SDK usage."""
    if delta_tokens == 0:
        return
    day = _day_stamp()
    global_key = f"ai:global_tokens:{day}"
    current = int(cache.get(global_key, 0) or 0)
    cache.set(global_key, max(0, current + delta_tokens), timeout=86400)


def _hash_payload(namespace: str, payload: str) -> str:
    digest = hashlib.sha256(f"{namespace}:{payload}".encode()).hexdigest()
    return f"ai:cache:{namespace}:{digest}"


def get_cached_payload(namespace: str, key_material: str) -> dict[str, object] | None:
    """Fetch a previously validated JSON response from cache without storing raw PII."""
    raw = cache.get(_hash_payload(namespace, key_material))
    if not raw or not isinstance(raw, str):
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except ValueError:
        return None


def set_cached_payload(namespace: str, key_material: str, data: dict[str, object]) -> None:
    """Cache validated JSON output up to ``AI_CACHE_TTL_SECONDS``."""
    cache.set(
        _hash_payload(namespace, key_material),
        json.dumps(data),
        timeout=int(settings.AI_CACHE_TTL_SECONDS),
    )
