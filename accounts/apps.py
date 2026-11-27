"""App configuration for accounts."""

from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Django AppConfig for user accounts and profiles."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"
