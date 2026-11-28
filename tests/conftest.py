"""Shared pytest fixtures ensuring deterministic offline defaults across developer .env setups."""

from collections.abc import Iterator

import pytest
from django.test import override_settings


@pytest.fixture(autouse=True)
def _default_offline_feature_flags() -> Iterator[None]:
    """Keep AI and Gmail disabled by default in tests so .env never triggers live API calls.

    Individual tests exercising live-enabled code paths opt in via ``override_settings``
    paired with mocked clients.
    """
    with override_settings(AI_ENABLED=False, GMAIL_ENABLED=False):
        yield
