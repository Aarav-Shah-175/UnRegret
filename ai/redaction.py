"""PII redaction and snippet minimization helpers before external AI calls or DB storage."""

from __future__ import annotations

import re

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_UPI_RE = re.compile(
    r"\b[A-Za-z0-9._-]{2,}@(?:ok\w+|ybl|ibl|axl|sbi|icici|hdfc|paytm|upi|apl|kotak)\b",
    re.IGNORECASE,
)
_MASKED_ACCT_RE = re.compile(
    r"\b(?:card|a/c|acct|account)\s*(?:no\.?|number|ending(?:\s+in)?)[:#\s-]*(?:[xX*]{2,}[\s-]*)?\d{3,4}\b"
    r"|\b[xX*]{4,}(?:[-\s]*[xX*]{4,})*[-\s]*\d{4}\b",
    re.IGNORECASE,
)
# 12 to 19 contiguous/spaced/hyphenated digits (card/bank), keeping comma currency like 1,23,456
_CARD_OR_ACCOUNT_NUM_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,19}(?!\d)")
# International (+country code ...) or Indian 10-digit mobile numbers starting with 6-9
_PHONE_RE = re.compile(
    r"(?<![\d₹$€£.])(?:\+\d{1,3}[-\s.]?\(?\d{2,5}\)?[-\s.]?\d{3,5}[-\s.]?\d{3,6}"
    r"|(?:\+?91[-\s.]?)?[6-9]\d{4}[-\s.]?\d{5}"
    r"|\(\d{3}\)[-\s.]?\d{3}[-\s.]?\d{4})(?!\d)"
)
_LABELED_ADDRESS_RE = re.compile(
    r"(?im)^(?:billing\s+address|shipping\s+address|address|ship\s+to|deliver\s+to)\s*:\s*.+$"
)
_STREET_ADDRESS_RE = re.compile(
    r"\b(?:\d{1,5}[A-Za-z]?\s+[A-Za-z0-9.'\-\s]{2,35}\s+"
    r"(?:Street|St\.?|Road|Rd\.?|Avenue|Ave\.?|Lane|Ln\.?|Boulevard|Blvd\.?|Drive|Dr\.?|Nagar|Marg|Colony|Layout|Vihar)"
    r"(?:,\s*[A-Za-z0-9\s-]{2,25}){0,2}"
    r"|(?:Flat|Apt|Apartment|Suite|House|H\.?\s*No\.?|Plot|Sector|Block)\s*#?[A-Za-z0-9/-]+"
    r"(?:,\s*[A-Za-z0-9\s-]{2,25}){1,3})\b",
    re.IGNORECASE,
)
_PIN_CODE_RE = re.compile(
    r"\b(?:PIN(?:\s*Code)?|Postal\s*Code)\s*[:\-]?\s*\d{5,6}\b", re.IGNORECASE
)
_WHITESPACE_RE = re.compile(r"[ \t]+")


def redact_pii(text: str, *, max_chars: int = 1500) -> str:
    """Strip emails, phone numbers, card/account numbers, UPI IDs, and street addresses."""
    if not text:
        return ""

    cleaned = _LABELED_ADDRESS_RE.sub("Address: [ADDRESS_REDACTED]", text)
    cleaned = _EMAIL_RE.sub("[EMAIL_REDACTED]", cleaned)
    cleaned = _UPI_RE.sub("[ACCOUNT_REDACTED]", cleaned)
    cleaned = _MASKED_ACCT_RE.sub("[ACCOUNT_REDACTED]", cleaned)
    cleaned = _CARD_OR_ACCOUNT_NUM_RE.sub("[ACCOUNT_REDACTED]", cleaned)
    cleaned = _PHONE_RE.sub("[PHONE_REDACTED]", cleaned)
    cleaned = _STREET_ADDRESS_RE.sub("[ADDRESS_REDACTED]", cleaned)
    cleaned = _PIN_CODE_RE.sub("[ADDRESS_REDACTED]", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()

    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip()
    return cleaned


def make_evidence_snippet(text: str, *, max_len: int = 200) -> str:
    """Produce a redacted single-line evidence snippet strictly <= ``max_len`` chars."""
    redacted = redact_pii(text, max_chars=max_len * 2)
    single_line = re.sub(r"\s+", " ", redacted).strip()
    if len(single_line) <= max_len:
        return single_line
    return f"{single_line[: max_len - 3].rstrip()}..."
