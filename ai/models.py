"""Database models for persistent user memory notes and item buddy notes."""

from django.conf import settings
from django.db import models


class MemoryNote(models.Model):
    """Compact persistent user context editable and deletable by the user."""

    class Kind(models.TextChoices):
        PREFERENCE = "preference", "Preference"
        GOAL = "goal", "Goal"
        PATTERN = "pattern", "Pattern"
        SUMMARY = "summary", "Rolling summary"
        CUSTOM = "custom", "Custom"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memory_notes",
    )
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.PREFERENCE)
    text = models.CharField(max_length=500)
    source = models.CharField(max_length=64, default="user")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        """Return kind and summary snippet."""
        return f"MemoryNote({self.user_id}, {self.kind})"


class AiNote(models.Model):
    """Cached buddy phrasing anchored to computed numeric facts for a commitment."""

    commitment = models.ForeignKey(
        "ledger.Commitment",
        on_delete=models.CASCADE,
        related_name="ai_notes",
    )
    text = models.TextField()
    facts_used = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        """Return commitment reference and timestamp."""
        return f"AiNote(commitment={self.commitment_id}, created={self.created_at:%Y-%m-%d})"
