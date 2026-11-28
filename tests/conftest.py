"""Shared pytest fixtures ensuring deterministic offline defaults across developer .env setups."""

from collections.abc import Iterator

import pytest
from django.core.cache import cache
from django.test import override_settings


@pytest.fixture(autouse=True)
def _default_offline_feature_flags() -> Iterator[None]:
    """Keep AI/Gmail off and clear rate-limit cache cleanly across isolated tests.

    Individual tests exercising live-enabled code paths opt in via ``override_settings``
    paired with mocked clients.
    """
    cache.clear()
    with override_settings(AI_ENABLED=False, GMAIL_ENABLED=False):
        yield
    cache.clear()
