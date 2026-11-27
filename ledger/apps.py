"""App configuration for ledger."""

from django.apps import AppConfig


class LedgerConfig(AppConfig):
    """Django AppConfig for the Regret Ledger domain."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "ledger"
