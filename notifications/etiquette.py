"""Question etiquette enforcement: daily caps, skip cooldowns, and no-repeat selection."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.contrib.auth.models import AbstractBaseUser
from django.utils import timezone

from accounts.models import UserProfile
from notifications.cadence import (
    extract_commitment_id_from_question_key,
    interval_days_for_profile,
    max_daily_prompts_for_profile,
    skip_cooldown_days_for_profile,
)
from notifications.models import PromptLog


@dataclass(frozen=True)
class EtiquetteDecision:
    """Result of applying prompt etiquette to candidate check-in commitments."""

    candidate_id: int | None
    paused_reason: str | None
    paused_message: str
    prompts_today: int
    daily_limit: int
    next_eligible_at: datetime | None


def evaluate_checkin_etiquette(
    user: AbstractBaseUser,
    profile: UserProfile,
    candidate_ids: Sequence[int],
    *,
    now: datetime | None = None,
) -> EtiquetteDecision:
    """Pick at most one check-in commitment respecting daily caps, cooldowns, and variety."""
    ref_now = timezone.localtime(now or timezone.now())
    today = ref_now.date()
    daily_limit = max_daily_prompts_for_profile(ask_less=profile.ask_less)

    if not candidate_ids:
        return EtiquetteDecision(
            candidate_id=None,
            paused_reason="no_candidates",
            paused_message="",
            prompts_today=0,
            daily_limit=daily_limit,
            next_eligible_at=None,
        )

    recent_logs = list(PromptLog.objects.filter(user=user).order_by("-asked_at", "-id")[:60])
    prompts_today = sum(
        1 for entry in recent_logs if timezone.localtime(entry.asked_at).date() == today
    )

    if prompts_today >= daily_limit:
        tomorrow_awake = ref_now.replace(
            hour=profile.quiet_hours_end.hour,
            minute=profile.quiet_hours_end.minute,
            second=0,
            microsecond=0,
        ) + timedelta(days=1)
        msg = (
            f"All caught up for today — keeping check-ins calm ({prompts_today}/{daily_limit} "
            "prompt limit reached)."
        )
        return EtiquetteDecision(
            candidate_id=None,
            paused_reason="daily_limit",
            paused_message=msg,
            prompts_today=prompts_today,
            daily_limit=daily_limit,
            next_eligible_at=tomorrow_awake,
        )

    interval_days = interval_days_for_profile(
        profile.check_in_frequency,
        profile.custom_check_in_days,
        ask_less=profile.ask_less,
    )
    skip_cooldown = skip_cooldown_days_for_profile(interval_days, ask_less=profile.ask_less)

    latest_by_cid: dict[int, PromptLog] = {}
    last_asked_cid: int | None = None
    for idx, entry in enumerate(recent_logs):
        cid = extract_commitment_id_from_question_key(entry.question_key)
        if cid is None:
            continue
        if idx == 0:
            last_asked_cid = cid
        if cid not in latest_by_cid:
            latest_by_cid[cid] = entry

    eligible: list[int] = []
    earliest_retry: datetime | None = None

    for cid in candidate_ids:
        prior = latest_by_cid.get(cid)
        if prior is None:
            eligible.append(cid)
            continue

        prior_local = timezone.localtime(prior.asked_at)
        days_since = (today - prior_local.date()).days
        required_wait = skip_cooldown if prior.skipped else interval_days
        if days_since >= required_wait:
            eligible.append(cid)
        else:
            candidate_retry = prior_local + timedelta(days=required_wait)
            if earliest_retry is None or candidate_retry < earliest_retry:
                earliest_retry = candidate_retry

    if not eligible:
        return EtiquetteDecision(
            candidate_id=None,
            paused_reason="cooldown",
            paused_message=(
                "Giving check-ins breathing room — we will nudge again on your schedule."
            ),
            prompts_today=prompts_today,
            daily_limit=daily_limit,
            next_eligible_at=earliest_retry,
        )

    # Never repeat the exact same commitment prompt twice in a row when alternatives exist.
    non_repeat = [cid for cid in eligible if cid != last_asked_cid]
    chosen = non_repeat[0] if non_repeat else eligible[0]

    # Even with a single commitment, avoid repeating back-to-back on the exact same day.
    if chosen == last_asked_cid and len(candidate_ids) > 1 and not non_repeat:
        chosen = eligible[0]

    return EtiquetteDecision(
        candidate_id=chosen,
        paused_reason=None,
        paused_message="",
        prompts_today=prompts_today,
        daily_limit=daily_limit,
        next_eligible_at=None,
    )
