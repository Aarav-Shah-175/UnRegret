"""Pure cadence, quiet-hours, and question-etiquette helpers (zero Django imports)."""

from __future__ import annotations

from datetime import time

_FREQUENCY_DAYS: dict[str, int] = {
    "daily": 1,
    "every_2_days": 2,
    "every_5_days": 5,
    "weekly": 7,
}


def interval_days_for_profile(
    frequency: str,
    custom_days: int | None = None,
    *,
    ask_less: bool = False,
) -> int:
    """Return check-in interval in days for a user's preference and Ask-less toggle."""
    normalized = (frequency or "every_2_days").strip().lower()
    if normalized == "custom":
        base = max(1, min(int(custom_days or 3), 30))
    else:
        base = _FREQUENCY_DAYS.get(normalized, 2)

    if ask_less:
        return max(2, base * 2)
    return base


def max_daily_prompts_for_profile(*, ask_less: bool = False) -> int:
    """Return maximum allowed prompts per day (default 2; lowered to 1 when Ask-less is on)."""
    return 1 if ask_less else 2


def skip_cooldown_days_for_profile(interval_days: int, *, ask_less: bool = False) -> int:
    """Return how many days to wait before re-asking a skipped item."""
    safe_interval = max(1, int(interval_days))
    if ask_less:
        return max(safe_interval * 2, 4)
    return max(safe_interval, 2)


def is_within_quiet_hours(
    current_time: time,
    quiet_start: time,
    quiet_end: time,
) -> bool:
    """Return True if ``current_time`` falls inside ``[quiet_start, quiet_end)``.

    Supports overnight spans such as ``22:00`` to ``08:00`` as well as same-day windows.
    Equal start and end times represent an empty quiet window and return ``False``.
    """
    if quiet_start == quiet_end:
        return False
    if quiet_start < quiet_end:
        return quiet_start <= current_time < quiet_end
    return current_time >= quiet_start or current_time < quiet_end


def extract_commitment_id_from_question_key(question_key: str) -> int | None:
    """Parse commitment ID from ``checkin:<id>:<YYYY-MM-DD>`` question keys."""
    if not question_key or not question_key.startswith("checkin:"):
        return None
    parts = question_key.split(":", 2)
    if len(parts) < 2 or not parts[1].isdigit():
        return None
    return int(parts[1])
