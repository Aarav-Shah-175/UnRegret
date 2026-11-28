"""Database models for monthly user reviews and saved report verdicts."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class MonthlyReview(models.Model):
    """User's month-end usage confirmation, worth verdict, and renewal decision."""

    class Verdict(models.TextChoices):
        WORTH_IT = "worth_it", "Worth it"
        OKAY = "okay", "Okay"
        REGRET = "regret", "Regret"

    class RenewDecision(models.TextChoices):
        RENEW = "renew", "Renew"
        DOWNGRADE = "downgrade", "Downgrade"
        PAUSE = "pause", "Pause"
        CANCEL = "cancel", "Cancel"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="monthly_reviews",
    )
    commitment = models.ForeignKey(
        "ledger.Commitment",
        on_delete=models.CASCADE,
        related_name="monthly_reviews",
    )
    month = models.DateField(help_text="First day of the reviewed calendar month.")
    actual_use = models.PositiveIntegerField(default=0)
    user_rating = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    verdict = models.CharField(max_length=16, choices=Verdict.choices, blank=True, default="")
    renew_decision = models.CharField(
        max_length=16,
        choices=RenewDecision.choices,
        blank=True,
        default="",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-month", "commitment"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "commitment", "month"],
                name="uniq_monthly_review_per_item",
            )
        ]

    def __str__(self) -> str:
        """Return reviewed commitment and month."""
        return f"MonthlyReview({self.user_id}, {self.commitment_id}, {self.month:%Y-%m})"
