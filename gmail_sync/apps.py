"""App configuration for gmail_sync."""

from django.apps import AppConfig


class GmailSyncConfig(AppConfig):
    """Django AppConfig for read-only Gmail receipt syncing."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "gmail_sync"
