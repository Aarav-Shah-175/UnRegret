"""App configuration for notifications."""

from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    """Django AppConfig for scheduled alerts, prompt logs, and notifications."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "notifications"
