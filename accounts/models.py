"""Database models for user profile, preferences, and onboarding state."""

from datetime import time

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class UserProfile(models.Model):
    """Per-user onboarding, budget, cadence, and privacy preferences."""

    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        EMPLOYEE = "employee", "Employee"
        BUSINESS = "business", "Business owner"
        OTHER = "other", "Other"

    class Frequency(models.TextChoices):
        DAILY = "daily", "Daily"
        EVERY_2_DAYS = "every_2_days", "Every 2 days"
        EVERY_5_DAYS = "every_5_days", "Every 5 days"
        WEEKLY = "weekly", "Weekly"
        CUSTOM = "custom", "Custom"

    class Currency(models.TextChoices):
        INR = "INR", "INR (₹)"
        USD = "USD", "USD ($)"
        EUR = "EUR", "EUR (€)"
        GBP = "GBP", "GBP (£)"

    class PeriodMode(models.TextChoices):
        CALENDAR_MONTH = "calendar_month", "Calendar month (1st to end of month)"
        BILLING_CYCLE = "billing_cycle", "Billing cycle window (cycle start date & duration)"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.EMPLOYEE)
    monthly_budget = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.INR)
    locale = models.CharField(max_length=16, default="en-IN")
    purposes = models.JSONField(default=list, blank=True)
    check_in_frequency = models.CharField(
        max_length=16,
        choices=Frequency.choices,
        default=Frequency.EVERY_2_DAYS,
    )
    custom_check_in_days = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
    )
    quiet_hours_start = models.TimeField(default=time(22, 0))
    quiet_hours_end = models.TimeField(default=time(8, 0))
    age_confirmed = models.BooleanField(default=False)
    ask_less = models.BooleanField(default=False)
    email_reminders_enabled = models.BooleanField(default=True)
    period_tracking_mode = models.CharField(
        max_length=20,
        choices=PeriodMode.choices,
        default=PeriodMode.CALENDAR_MONTH,
    )
    next_reminder_at = models.DateTimeField(null=True, blank=True)
    onboarding_completed = models.BooleanField(default=False)
    onboarding_step = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        """Return readable profile identifier."""
        return f"Profile({self.user_id}, {self.role})"

    @property
    def can_connect_gmail(self) -> bool:
        """Return True only if user has confirmed they are 18 or older."""
        return self.age_confirmed


class PreferenceWeight(models.Model):
    """User-stated importance rating (1 to 5) for a commitment or category."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="preference_weights",
    )
    category = models.CharField(max_length=64, blank=True, default="")
    commitment = models.ForeignKey(
        "ledger.Commitment",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="preference_weights",
    )
    weight = models.PositiveSmallIntegerField(
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "commitment"],
                condition=Q(commitment__isnull=False),
                name="uniq_pref_weight_per_commitment",
            ),
            models.UniqueConstraint(
                fields=["user", "category"],
                condition=Q(commitment__isnull=True),
                name="uniq_pref_weight_per_category",
            ),
        ]

    def __str__(self) -> str:
        """Return readable weight label."""
        target = self.commitment_id or self.category or "general"
        return f"PreferenceWeight(user={self.user_id}, target={target}, weight={self.weight})"
