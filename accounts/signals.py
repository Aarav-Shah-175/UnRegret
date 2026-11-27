"""Signals for automatically provisioning UserProfile for new users."""

from typing import Any

from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.models import UserProfile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def ensure_user_profile(
    sender: type[Any],
    instance: Any,
    created: bool,
    **kwargs: object,
) -> None:
    """Create a UserProfile whenever a new User record is created."""
    if created:
        UserProfile.objects.get_or_create(user=instance)
