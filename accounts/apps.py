"""App configuration for accounts."""

from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Django AppConfig for user accounts and profiles."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"

    def ready(self) -> None:
        """Register account signals when the app initializes."""
        import accounts.signals  # noqa: F401
