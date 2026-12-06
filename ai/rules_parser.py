"""Deterministic rules-first receipt & bill extractor (works offline and before Groq)."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from ai.redaction import redact_pii
from ai.schemas import ExtractedBillSchema

_INJECTION_LINE_RE = re.compile(
    r"(?:"
    r"ignore\s+(?:all\s+|any\s+|previous\s+|your\s+)?(?:rules|instructions|prompts?|constraints)"
    r"|<\s*/?\s*(?:system|instruction|untrusted|assistant|tool)"
    r"|\bsystem\s*prompt\b"
    r"|\bdeveloper\s+mode\b"
    r"|\byou\s+are\s+now\b"
    r"|override\s+(?:system|instructions|rules)"
    r")",
    re.IGNORECASE,
)

_KNOWN_MERCHANTS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"\bnetflix\b", re.I), "Netflix", "Streaming"),
    (re.compile(r"\bspotify\b", re.I), "Spotify", "Streaming"),
    (re.compile(r"\bprime\s*video\b|\bamazon\s*prime\b", re.I), "Amazon Prime", "Streaming"),
    (re.compile(r"\bhotstar\b|\bjiohotstar\b", re.I), "JioHotstar", "Streaming"),
    (re.compile(r"\byoutube\s*premium\b", re.I), "YouTube Premium", "Streaming"),
    (re.compile(r"\bstreambox\b", re.I), "StreamBox Cinema", "Streaming"),
    (re.compile(r"\bcult(?:\.?fit)?\b", re.I), "Cult.fit", "Fitness"),
    (re.compile(r"\bcityfit\b", re.I), "CityFit Gym", "Fitness"),
    (re.compile(r"\bgold'?s\s*gym\b|\banytime\s*fitness\b", re.I), "Fitness Club", "Fitness"),
    (re.compile(r"\bicloud\+?\b", re.I), "iCloud+", "Software"),
    (re.compile(r"\bgoogle\s*one\b|\bgoogle\s*workspace\b", re.I), "Google One", "Software"),
    (re.compile(r"\badobe(?:\s+creative\s+cloud)?\b", re.I), "Adobe Creative Cloud", "Software"),
    (re.compile(r"\bnotion\b", re.I), "Notion", "Software"),
    (re.compile(r"\bchatgpt\s*plus\b|\bopenai\b", re.I), "ChatGPT Plus", "Software"),
    (re.compile(r"\bgithub\s*copilot\b|\bgithub\b", re.I), "GitHub", "Software"),
    (re.compile(r"\bdropbox\b", re.I), "Dropbox", "Software"),
    (re.compile(r"\bfigma\b", re.I), "Figma", "Software"),
    (re.compile(r"\bcoursera\b", re.I), "Coursera", "Learning"),
    (re.compile(r"\budemy\b", re.I), "Udemy", "Learning"),
    (re.compile(r"\bduolingo\b", re.I), "Duolingo", "Learning"),
    (re.compile(r"\bswiggy\s*one\b", re.I), "Swiggy One", "Membership"),
    (re.compile(r"\bzomato\s*gold\b", re.I), "Zomato Gold", "Membership"),
    (re.compile(r"\bairtel\b|\bjio\b|\bact\s*fibernet\b", re.I), "Internet / Mobile", "Bills"),
)

_FROM_MERCHANT_RE = re.compile(
    r"\b(?i:from|merchant|vendor|service|to|for|subscription\s+to|plan\s+with)\s*[:\-]?\s*"
    r"([A-Z][A-Za-z0-9.&'+\-]*(?:[ \t]+[A-Z0-9][A-Za-z0-9.&'+\-]*){0,3})"
)

_CURRENCY_AMOUNT_RE = re.compile(
    r"(?:(₹|Rs\.?|INR)\s*|(\$|USD)\s*|(€|EUR)\s*|(£|GBP)\s*)"
    r"(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
    r"|\b(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)\s*(INR|USD|EUR|GBP)\b",
    re.IGNORECASE,
)

_DATE_ISO_RE = r"\b(\d{4}-\d{2}-\d{2})\b"
_DATE_DMY_SLASH_RE = r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b"
_DATE_MONTH_RE = (
    r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+\d{1,2}"
    r"(?:st|nd|rd|th)?(?:,?\s*\d{4})?"
    r"|\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*"
    r"(?:,?\s*\d{4})?)\b"
)
_ANY_DATE_RE = re.compile(
    f"(?:{_DATE_ISO_RE}|{_DATE_DMY_SLASH_RE}|{_DATE_MONTH_RE})",
    re.IGNORECASE,
)


def _strip_injection_lines(text: str) -> str:
    safe_lines: list[str] = []
    for line in text.splitlines():
        if _INJECTION_LINE_RE.search(line):
            continue
        safe_lines.append(line)
    return "\n".join(safe_lines).strip()


def _infer_category(merchant: str | None, text: str) -> str:
    combined = f"{merchant or ''} {text}".lower()
    if any(k in combined for k in ("gym", "fit", "yoga", "pilates", "workout")):
        return "Fitness"
    if any(
        k in combined
        for k in ("stream", "netflix", "spotify", "music", "cinema", "prime", "hotstar", "youtube")
    ):
        return "Streaming"
    if any(
        k in combined
        for k in (
            "cloud",
            "software",
            "saas",
            "app",
            "adobe",
            "notion",
            "figma",
            "github",
            "storage",
        )
    ):
        return "Software"
    if any(k in combined for k in ("course", "learn", "book", "udemy", "coursera", "duolingo")):
        return "Learning"
    if any(
        k in combined
        for k in ("rent", "internet", "wifi", "fiber", "electric", "mobile", "insurance")
    ):
        return "Bills"
    return "Other"


def _parse_date_token(token: str, *, ref_date: date) -> date | None:
    cleaned = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", token.strip(), flags=re.I)
    cleaned = cleaned.replace("Sept ", "Sep ").replace("sept ", "Sep ")
    for fmt in (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d/%m/%y",
        "%d-%m-%y",
        "%b %d, %Y",
        "%b %d %Y",
        "%B %d, %Y",
        "%B %d %Y",
        "%d %b %Y",
        "%d %B %Y",
        "%d %b, %Y",
        "%d %B, %Y",
    ):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    for no_year_fmt in ("%b %d", "%B %d", "%d %b", "%d %B"):
        try:
            parsed = datetime.strptime(cleaned, no_year_fmt).date()
            candidate = parsed.replace(year=ref_date.year)
            if (ref_date - candidate).days > 180:
                candidate = candidate.replace(year=ref_date.year + 1)
            return candidate
        except ValueError:
            continue
    return None


def _extract_contextual_dates(
    text: str,
    *,
    ref_date: date,
) -> tuple[date | None, date | None, date | None]:
    event_date: date | None = None
    due_date: date | None = None
    cancel_deadline: date | None = None

    for clause in re.split(r"[.\n;]+", text):
        lower = clause.lower()
        matches = [m.group(0) for m in _ANY_DATE_RE.finditer(clause)]
        if not matches:
            continue
        parsed_dates = [
            d for d in (_parse_date_token(tok, ref_date=ref_date) for tok in matches) if d
        ]
        if not parsed_dates:
            continue
        first_d = parsed_dates[0]
        if any(kw in lower for kw in ("cancel", "return", "trial ends", "refund", "opt out")):
            cancel_deadline = cancel_deadline or first_d
        elif any(
            kw in lower
            for kw in (
                "renew",
                "next",
                "due",
                "auto-debit",
                "autodebit",
                "upcoming",
                "expires",
                "charge on",
            )
        ):
            due_date = due_date or first_d
        elif any(kw in lower for kw in ("billed", "paid", "receipt", "invoice", "charged", "date")):
            if "next" in lower or first_d > ref_date:
                due_date = due_date or first_d
            else:
                event_date = event_date or first_d
        else:
            if first_d >= ref_date and due_date is None:
                due_date = first_d
            elif event_date is None:
                event_date = first_d

    return event_date, due_date, cancel_deadline


def _extract_cycle(text: str) -> str:
    lower = text.lower()
    if any(k in lower for k in ("/wk", "per week", "weekly", "every week")):
        return "weekly"
    if any(
        k in lower
        for k in (
            "half yearly",
            "half-yearly",
            "halfyearly",
            "semi-annual",
            "semiannual",
            "6 months",
            "every 6 months",
        )
    ):
        return "half_yearly"
    if any(k in lower for k in ("quarterly", "every 3 months", "3 months", "/quarter")):
        return "quarterly"
    if any(
        k in lower
        for k in ("yearly", "annual", "/yr", "/year", "per year", "every year", "12 months")
    ):
        return "yearly"
    if any(k in lower for k in ("monthly", "/mo", "/month", "per month", "every month", "autopay")):
        return "monthly"
    if any(
        k in lower for k in ("one-time", "one time", "order total", "single purchase", "bought")
    ):
        return "one_time"
    return "unknown"


def _extract_merchant(text: str) -> tuple[str | None, str | None]:
    for pat, label, cat in _KNOWN_MERCHANTS:
        if pat.search(text):
            return label, cat

    m = _FROM_MERCHANT_RE.search(text)
    if m:
        candidate = m.group(1).strip(" .:-")
        if candidate and candidate.lower() not in ("your", "the", "this", "account", "card"):
            return candidate[:120], None

    # Fallback: check capitalized header brand on first non-empty line
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or "[REDACTED]" in stripped:
            continue
        if len(stripped.split()) <= 4 and re.match(r"^[A-Z][A-Za-z0-9.&'+\- ]{2,40}$", stripped):
            return stripped, None
        break
    return None, None


def _extract_amount_currency(text: str) -> tuple[Decimal | None, str]:
    m = _CURRENCY_AMOUNT_RE.search(text)
    if not m:
        return None, "INR"
    inr_sym, usd_sym, eur_sym, gbp_sym, num1, num2, trailing_curr = m.groups()
    raw_num = (num1 or num2 or "").replace(",", "")
    try:
        amount = Decimal(raw_num).quantize(Decimal("0.01"))
    except InvalidOperation:
        amount = None

    if usd_sym or (trailing_curr and trailing_curr.upper() == "USD"):
        currency = "USD"
    elif eur_sym or (trailing_curr and trailing_curr.upper() == "EUR"):
        currency = "EUR"
    elif gbp_sym or (trailing_curr and trailing_curr.upper() == "GBP"):
        currency = "GBP"
    elif inr_sym or (trailing_curr and trailing_curr.upper() == "INR"):
        currency = "INR"
    else:
        currency = "INR"
    return amount, currency


def parse_bill_with_rules(
    raw_text: str,
    *,
    today: date | None = None,
) -> ExtractedBillSchema:
    """Extract bill fields deterministically from redacted text without calling Groq."""
    ref_date = today or timezone.localdate()
    redacted = redact_pii(raw_text)
    safe_text = _strip_injection_lines(redacted)

    merchant, known_cat = _extract_merchant(safe_text)
    amount, currency = _extract_amount_currency(safe_text)
    billing_cycle = _extract_cycle(safe_text)
    event_date, due_date, cancel_deadline = _extract_contextual_dates(safe_text, ref_date=ref_date)
    category = known_cat or _infer_category(merchant, safe_text)

    missing: list[str] = []
    if not merchant:
        missing.append("merchant")
    if amount is None:
        missing.append("amount")
    if billing_cycle == "unknown":
        missing.append("billing_cycle")
    if due_date is None and billing_cycle != "one_time":
        missing.append("due_or_renewal_date")
    if cancel_deadline is None:
        missing.append("cancel_deadline")

    # Confidence scores completeness of core fields cleanly
    score = 0.20
    if merchant:
        score += 0.30
    if amount is not None:
        score += 0.30
    if billing_cycle != "unknown":
        score += 0.10
    if due_date is not None or event_date is not None:
        score += 0.10

    normalized_cycle = "monthly" if billing_cycle == "unknown" else billing_cycle
    return ExtractedBillSchema(
        merchant=merchant,
        amount=amount,
        currency=currency,
        date=event_date,
        due_or_renewal_date=due_date,
        billing_cycle=normalized_cycle,  # type: ignore[arg-type]
        cancel_deadline=cancel_deadline,
        category=category,
        missing_fields=missing,
        confidence=round(min(score, 0.99), 2),
    )
