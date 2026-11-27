"""App configuration for reports."""

from django.apps import AppConfig


class ReportsConfig(AppConfig):
    """Django AppConfig for monthly reports and exports."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "reports"
