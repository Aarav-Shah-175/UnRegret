"""App configuration for ai."""

from django.apps import AppConfig


class AiConfig(AppConfig):
    """Django AppConfig for AI buddy notes, redaction, and memory."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "ai"
