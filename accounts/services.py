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
