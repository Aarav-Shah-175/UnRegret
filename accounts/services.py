"""Business logic services for accounts, onboarding, formatting, and privacy."""

from decimal import Decimal
from typing import Any

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction

from accounts.models import PreferenceWeight, UserProfile
from ai.models import MemoryNote
from gmail_sync.models import GmailConnection
from ledger.models import Commitment
from notifications.models import Notification, PromptLog
from reports.models import MonthlyReview

User = get_user_model()

CURRENCY_SYMBOLS: dict[str, str] = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
}

CURRENCY_DEFAULT_LOCALES: dict[str, str] = {
    "INR": "en-IN",
    "USD": "en-US",
    "EUR": "en-IE",
    "GBP": "en-GB",
}

VALID_PURPOSES: set[str] = {"track", "advice", "worth"}


def format_money(
    amount: Decimal | int | float,
    currency: str = "INR",
    locale: str = "en-IN",
) -> str:
    """Format a monetary amount with currency symbol and Indian or Western grouping."""
    symbol = CURRENCY_SYMBOLS.get(currency, f"{currency} ")
    dec = Decimal(str(amount)).quantize(Decimal("0.01"))
    sign = "-" if dec < 0 else ""
    dec = abs(dec)

    whole_str, frac_str = f"{dec:.2f}".split(".")
    if currency == "INR" or locale == "en-IN":
        if len(whole_str) > 3:
            last_three = whole_str[-3:]
            rest = whole_str[:-3]
            groups: list[str] = []
            while len(rest) > 2:
                groups.append(rest[-2:])
                rest = rest[:-2]
            if rest:
                groups.append(rest)
            grouped_whole = f"{','.join(reversed(groups))},{last_three}"
        else:
            grouped_whole = whole_str
    else:
        grouped_whole = f"{int(whole_str):,}"

    if frac_str == "00":
        return f"{sign}{symbol}{grouped_whole}"
    return f"{sign}{symbol}{grouped_whole}.{frac_str}"


def get_or_create_profile(user: AbstractBaseUser) -> UserProfile:
    """Return the user's UserProfile, creating it with safe defaults if missing."""
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


def save_onboarding_step(
    profile: UserProfile,
    step: int,
    cleaned_data: dict[str, Any],
    *,
    skip: bool = False,
) -> UserProfile:
    """Persist one onboarding screen's answer (or skip) to UserProfile."""
    if not skip:
        if step == 1:
            profile.role = cleaned_data["role"]
        elif step == 2:
            profile.monthly_budget = cleaned_data.get("monthly_budget")
            currency = cleaned_data.get("currency") or profile.currency
            profile.currency = currency
            profile.locale = CURRENCY_DEFAULT_LOCALES.get(currency, "en-US")
        elif step == 3:
            raw_purposes = cleaned_data.get("purposes") or []
            profile.purposes = [p for p in raw_purposes if p in VALID_PURPOSES]
        elif step == 4:
            profile.check_in_frequency = cleaned_data["check_in_frequency"]
            profile.custom_check_in_days = (
                cleaned_data.get("custom_check_in_days")
                if profile.check_in_frequency == UserProfile.Frequency.CUSTOM
                else None
            )
            profile.quiet_hours_start = cleaned_data["quiet_hours_start"]
            profile.quiet_hours_end = cleaned_data["quiet_hours_end"]
            profile.age_confirmed = bool(cleaned_data.get("age_confirmed", False))

    if step >= 4:
        profile.onboarding_step = 4
        profile.onboarding_completed = True
    else:
        profile.onboarding_step = max(profile.onboarding_step, step + 1)

    profile.save()
    return profile


def update_profile_settings(
    profile: UserProfile,
    cleaned_data: dict[str, Any],
) -> UserProfile:
    """Update user profile settings from the Settings page."""
    profile.role = cleaned_data["role"]
    profile.monthly_budget = cleaned_data.get("monthly_budget")
    currency = cleaned_data["currency"]
    profile.currency = currency
    profile.locale = cleaned_data.get("locale") or CURRENCY_DEFAULT_LOCALES.get(currency, "en-US")
    raw_purposes = cleaned_data.get("purposes") or []
    profile.purposes = [p for p in raw_purposes if p in VALID_PURPOSES]
    profile.check_in_frequency = cleaned_data["check_in_frequency"]
    if cleaned_data.get("period_tracking_mode") in (
        UserProfile.PeriodMode.CALENDAR_MONTH,
        UserProfile.PeriodMode.BILLING_CYCLE,
    ):
        profile.period_tracking_mode = str(cleaned_data["period_tracking_mode"])
    profile.custom_check_in_days = (
        cleaned_data.get("custom_check_in_days")
        if profile.check_in_frequency == UserProfile.Frequency.CUSTOM
        else None
    )
    profile.quiet_hours_start = cleaned_data["quiet_hours_start"]
    profile.quiet_hours_end = cleaned_data["quiet_hours_end"]
    profile.age_confirmed = bool(cleaned_data.get("age_confirmed", False))
    profile.ask_less = bool(cleaned_data.get("ask_less", False))
    profile.email_reminders_enabled = bool(cleaned_data.get("email_reminders_enabled", False))
    profile.next_reminder_at = None
    profile.save()
    return profile


@transaction.atomic
def delete_user_account_data(user: AbstractBaseUser) -> None:
    """Permanently delete all user-owned data and the User account itself."""
    PromptLog.objects.filter(user=user).delete()
    Notification.objects.filter(user=user).delete()
    MemoryNote.objects.filter(user=user).delete()
    MonthlyReview.objects.filter(user=user).delete()
    PreferenceWeight.objects.filter(user=user).delete()
    Commitment.objects.filter(user=user).delete()
    GmailConnection.objects.filter(user=user).delete()
    UserProfile.objects.filter(user=user).delete()
    user.delete()


def dev_login_or_create_user(email: str, first_name: str = "") -> Any:
    """Create or fetch a local development user without a password (DEBUG only)."""
    normalized = email.strip().lower()
    user = User.objects.filter(email__iexact=normalized).first()
    if user is None:
        base_username = normalized.split("@")[0][:24] or "devuser"
        username = base_username
        suffix = 1
        while User.objects.filter(username=username).exists():
            suffix += 1
            username = f"{base_username[:20]}_{suffix}"
        user = User.objects.create(
            username=username,
            email=normalized,
            first_name=first_name or base_username.title(),
        )
        user.set_unusable_password()
        user.save()
    get_or_create_profile(user)
    return user


def export_user_data_payload(user: AbstractBaseUser) -> dict[str, object]:
    """Export all user-owned UnRegret data as a sanitized JSON-serializable dictionary."""
    from ai.models import AiNote
    from ledger.models import PromisePlan, UsageEvent

    profile = get_or_create_profile(user)
    gmail_conn = GmailConnection.objects.filter(user=user).first()
    commitments = list(
        Commitment.objects.filter(user=user)
        .select_related("promise_plan")
        .order_by("created_at", "id")
    )
    commitment_ids = [c.pk for c in commitments]
    events = list(
        UsageEvent.objects.filter(commitment_id__in=commitment_ids).order_by("date", "id")
    )
    ai_notes = list(
        AiNote.objects.filter(commitment_id__in=commitment_ids).order_by("created_at", "id")
    )

    events_by_cid: dict[int, list[dict[str, object]]] = {}
    for ev in events:
        events_by_cid.setdefault(ev.commitment_id, []).append(
            {"date": ev.date.isoformat(), "count": ev.count}
        )

    notes_by_cid: dict[int, list[dict[str, object]]] = {}
    for note in ai_notes:
        notes_by_cid.setdefault(note.commitment_id, []).append(
            {
                "text": note.text,
                "facts_used": note.facts_used,
                "created_at": note.created_at.isoformat(),
            }
        )

    serialized_commitments: list[dict[str, object]] = []
    for item in commitments:
        try:
            promised = item.promise_plan.promised_uses_per_month
        except PromisePlan.DoesNotExist:
            promised = None
        serialized_commitments.append(
            {
                "id": item.pk,
                "merchant": item.merchant,
                "category": item.category,
                "amount": str(item.amount),
                "currency": item.currency,
                "billing_cycle": item.billing_cycle,
                "next_due": item.next_due.isoformat() if item.next_due else None,
                "cancel_deadline": (
                    item.cancel_deadline.isoformat() if item.cancel_deadline else None
                ),
                "cycle_start": item.cycle_start.isoformat() if item.cycle_start else None,
                "source": item.source,
                "status": item.status,
                "personal_or_business": item.personal_or_business,
                "confirmed": item.confirmed,
                "sender_domain": item.sender_domain,
                "evidence_snippet": item.evidence_snippet,
                "cancel_url": item.cancel_url,
                "promised_uses_per_month": promised,
                "usage_events": events_by_cid.get(item.pk, []),
                "ai_notes": notes_by_cid.get(item.pk, []),
            }
        )

    return {
        "account": {
            "email": getattr(user, "email", ""),
            "username": getattr(user, "username", ""),
            "first_name": getattr(user, "first_name", ""),
        },
        "profile": {
            "role": profile.role,
            "monthly_budget": (
                str(profile.monthly_budget) if profile.monthly_budget is not None else None
            ),
            "currency": profile.currency,
            "locale": profile.locale,
            "purposes": list(profile.purposes or []),
            "check_in_frequency": profile.check_in_frequency,
            "custom_check_in_days": profile.custom_check_in_days,
            "quiet_hours_start": profile.quiet_hours_start.isoformat(),
            "quiet_hours_end": profile.quiet_hours_end.isoformat(),
            "age_confirmed": profile.age_confirmed,
            "ask_less": profile.ask_less,
            "email_reminders_enabled": profile.email_reminders_enabled,
        },
        "preference_weights": [
            {
                "category": w.category,
                "commitment_id": w.commitment_id,
                "weight": w.weight,
            }
            for w in PreferenceWeight.objects.filter(user=user).order_by("id")
        ],
        "gmail_connection": (
            {
                "status": gmail_conn.status,
                "scope": gmail_conn.scope,
                "last_sync": gmail_conn.last_sync.isoformat() if gmail_conn.last_sync else None,
            }
            if gmail_conn is not None
            else None
        ),
        "commitments": serialized_commitments,
        "monthly_reviews": [
            {
                "commitment_id": r.commitment_id,
                "month": r.month.isoformat(),
                "actual_use": r.actual_use,
                "user_rating": r.user_rating,
                "verdict": r.verdict,
                "renew_decision": r.renew_decision,
            }
            for r in MonthlyReview.objects.filter(user=user).order_by("month", "commitment_id")
        ],
        "memory_notes": [
            {
                "kind": m.kind,
                "text": m.text,
                "source": m.source,
                "created_at": m.created_at.isoformat(),
            }
            for m in MemoryNote.objects.filter(user=user).order_by("created_at", "id")
        ],
        "prompt_logs": [
            {
                "question_key": log.question_key,
                "asked_at": log.asked_at.isoformat(),
                "skipped": log.skipped,
            }
            for log in PromptLog.objects.filter(user=user).order_by("asked_at", "id")
        ],
        "notifications": [
            {
                "kind": n.kind,
                "due_at": n.due_at.isoformat(),
                "sent_at": n.sent_at.isoformat() if n.sent_at else None,
                "read_at": n.read_at.isoformat() if n.read_at else None,
                "payload": n.payload,
            }
            for n in Notification.objects.filter(user=user).order_by("due_at", "id")
        ],
    }
