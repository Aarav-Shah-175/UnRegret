"""Database models for question etiquette prompt logs and user notifications."""

from django.conf import settings
from django.db import models


class PromptLog(models.Model):
    """Tracks asked and skipped prompts to respect daily limits and cooldowns."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="prompt_logs",
    )
    question_key = models.CharField(max_length=120)
    asked_at = models.DateTimeField(auto_now_add=True)
    skipped = models.BooleanField(default=False)

    class Meta:
        ordering = ["-asked_at"]
        indexes = [models.Index(fields=["user", "question_key", "asked_at"])]

    def __str__(self) -> str:
        """Return user and question key."""
        return f"PromptLog({self.user_id}, {self.question_key}, skipped={self.skipped})"


class Notification(models.Model):
    """Idempotent in-app and optional email notification log."""

    class Kind(models.TextChoices):
        CHECKIN = "checkin", "Check-in reminder"
        REGRET_WINDOW = "regret_window", "Regret window alert"
        RENEWAL = "renewal", "Renewal reminder"
        GMAIL_RECONNECT = "gmail_reconnect", "Reconnect Gmail"
        MONTHLY_REPORT = "monthly_report", "Monthly report ready"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    kind = models.CharField(max_length=24, choices=Kind.choices)
    due_at = models.DateTimeField()
    sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    payload = models.JSONField(default=dict)
    idempotency_key = models.CharField(max_length=160, unique=True)

    class Meta:
        ordering = ["-due_at"]
        indexes = [
            models.Index(fields=["user", "due_at"]),
            models.Index(fields=["user", "read_at"]),
        ]

    def __str__(self) -> str:
        """Return notification kind and user."""
        return f"Notification({self.user_id}, {self.kind})"
