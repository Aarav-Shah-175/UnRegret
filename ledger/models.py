"""Database models for commitments, promise plans, and usage events."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Commitment(models.Model):
    """Subscription, bill, or purchase tracked by the user."""

    class BillingCycle(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        QUARTERLY = "quarterly", "Quarterly"
        HALF_YEARLY = "half_yearly", "Half-yearly"
        YEARLY = "yearly", "Yearly"
        WEEKLY = "weekly", "Weekly"
        ONE_TIME = "one_time", "One-time"

    class Source(models.TextChoices):
        MANUAL = "manual", "Manual"
        GMAIL = "gmail", "Gmail"
        PASTED = "pasted", "Pasted"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ENDING_SOON = "ending_soon", "Ending soon"
        RENEWED = "renewed", "Renewed"
        CANCELLED = "cancelled", "Cancelled"

    class ScopeTag(models.TextChoices):
        PERSONAL = "personal", "Personal"
        BUSINESS = "business", "Business"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="commitments",
    )
    merchant = models.CharField(max_length=120)
    category = models.CharField(max_length=64, default="Other")
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency = models.CharField(max_length=3, default="INR")
    billing_cycle = models.CharField(
        max_length=16,
        choices=BillingCycle.choices,
        default=BillingCycle.MONTHLY,
    )
    next_due = models.DateField(null=True, blank=True)
    cancel_deadline = models.DateField(null=True, blank=True)
    cycle_start = models.DateField(null=True, blank=True)
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.MANUAL)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    personal_or_business = models.CharField(
        max_length=16,
        choices=ScopeTag.choices,
        default=ScopeTag.PERSONAL,
    )
    confirmed = models.BooleanField(default=True)
    source_message_id = models.CharField(max_length=128, blank=True, default="")
    sender_domain = models.CharField(max_length=128, blank=True, default="")
    evidence_snippet = models.CharField(max_length=200, blank=True, default="")
    cancel_url = models.URLField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["next_due", "merchant"]
        indexes = [
            models.Index(fields=["user", "confirmed", "status"]),
            models.Index(fields=["user", "source_message_id"]),
        ]

    def __str__(self) -> str:
        """Return merchant and user identifier."""
        return f"{self.merchant} ({self.user_id})"


class PromisePlan(models.Model):
    """User's planned monthly usage target for a recurring commitment."""

    commitment = models.OneToOneField(
        Commitment,
        on_delete=models.CASCADE,
        related_name="promise_plan",
    )
    promised_uses_per_month = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        """Return promise description."""
        target = (
            f"{self.promised_uses_per_month}/mo"
            if self.promised_uses_per_month is not None
            else "not sure yet"
        )
        return f"PromisePlan({self.commitment_id}: {target})"


class UsageEvent(models.Model):
    """Recorded check-in or usage occurrence for a commitment."""

    commitment = models.ForeignKey(
        Commitment,
        on_delete=models.CASCADE,
        related_name="usage_events",
    )
    date = models.DateField()
    count = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self) -> str:
        """Return date and count for usage event."""
        return f"UsageEvent({self.commitment_id}, {self.date}, x{self.count})"
