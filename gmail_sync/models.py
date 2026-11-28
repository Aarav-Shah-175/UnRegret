"""Database models for encrypted Gmail connections and sync metadata."""

from django.conf import settings
from django.db import models


class GmailConnection(models.Model):
    """Per-user read-only Gmail OAuth state with Fernet-encrypted refresh token."""

    class Status(models.TextChoices):
        DISCONNECTED = "disconnected", "Disconnected"
        CONNECTED = "connected", "Connected"
        EXPIRED = "expired", "Expired"
        REVOKED = "revoked", "Revoked"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="gmail_connection",
    )
    encrypted_refresh_token = models.BinaryField(blank=True, default=b"")
    scope = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DISCONNECTED)
    last_sync = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        """Return connection user and status."""
        return f"GmailConnection({self.user_id}, {self.status})"
