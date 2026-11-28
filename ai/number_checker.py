"""Deterministic numeric fact verification for LLM-phrased messages."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation

_NUMBER_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?%?")


def _extract_decimal_tokens(text: str) -> list[Decimal]:
    tokens: list[Decimal] = []
    for match in _NUMBER_TOKEN_RE.finditer(text):
        raw = match.group(0).rstrip("%").replace(",", "")
        try:
            tokens.append(Decimal(raw).normalize())
        except InvalidOperation:
            continue
    return tokens


def _collect_allowed_numbers(value: object, target: set[Decimal]) -> None:
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, (int, Decimal)):
        try:
            target.add(Decimal(str(value)).normalize())
        except InvalidOperation:
            return
        return
    if isinstance(value, float):
        try:
            target.add(Decimal(str(value)).normalize())
        except InvalidOperation:
            return
        return
    if isinstance(value, str):
        for dec in _extract_decimal_tokens(value):
            target.add(dec)
        return
    if isinstance(value, Mapping):
        for v in value.values():
            _collect_allowed_numbers(v, target)
        return
    if isinstance(value, Sequence):
        for item in value:
            _collect_allowed_numbers(item, target)


def verify_numbers_against_facts(
    message: str,
    facts: Mapping[str, object],
) -> bool:
    """Return True iff every numeric token in ``message`` exists in ``facts``."""
    allowed: set[Decimal] = set()
    _collect_allowed_numbers(facts, allowed)

    found = _extract_decimal_tokens(message)
    for num in found:
        if num not in allowed:
            return False
    return True
