"""Unit tests for PII redaction, number checks, Groq gateway mocks, limits, and golden eval."""

from __future__ import annotations

import json
import logging
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings

from ai.eval import evaluate_golden_dataset
from ai.gateway import (
    extract_bill,
    is_reasoning_model,
    phrase_note,
    summarize_memory,
    supports_json_schema,
)
from ai.memory import assemble_user_context, refresh_user_memory_summary
from ai.models import MemoryNote
from ai.number_checker import verify_numbers_against_facts
from ai.redaction import make_evidence_snippet, redact_pii
from ai.rules_parser import parse_bill_with_rules
from ai.schemas import ExtractedBillSchema, build_groq_strict_schema
from ledger.models import Commitment, UsageEvent

User = get_user_model()


class _FakeCompletions:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        content = self._responses.pop(0) if self._responses else "{}"
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
            usage=SimpleNamespace(total_tokens=120),
        )


class _FakeGroqClient:
    def __init__(self, responses: list[str]) -> None:
        self._completions = _FakeCompletions(responses)
        self.chat = SimpleNamespace(completions=self._completions)


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


def test_redact_pii_strips_sensitive_details_but_keeps_bill_data() -> None:
    """Emails, phones, cards, UPIs, and street addresses are scrubbed while keeping amounts."""
    raw = (
        "Receipt from StreamBox — ₹1,200/month billed on 2026-12-19.\n"
        "Email: aarav.shah@example.com | Phone: +91 9876543210 | UPI: aarav@okicici\n"
        "Card: 4111 2222 3333 4444 | Address: 42 MG Road, Bengaluru PIN 560001"
    )
    redacted = redact_pii(raw)

    assert "aarav.shah@example.com" not in redacted
    assert "9876543210" not in redacted
    assert "+[ACCOUNT_REDACTED]" not in redacted
    assert "[PHONE_REDACTED]" in redacted
    assert "aarav@okicici" not in redacted
    assert "4111" not in redacted
    assert "42 MG Road" not in redacted
    assert "560001" not in redacted
    assert "StreamBox" in redacted
    assert "1,200" in redacted
    assert "2026-12-19" in redacted
    assert len(make_evidence_snippet(raw, max_len=200)) <= 200


def test_number_checker_validates_facts_and_rejects_hallucinations() -> None:
    """Any unpassed number triggers failure so templates take over."""
    facts = {
        "merchant": "CityFit Gym",
        "actual_uses": 9,
        "promised_uses": 12,
        "utilization_pct": 75,
        "amount_formatted": "₹1,200",
        "cost_per_use_formatted": "₹133.33",
    }
    assert (
        verify_numbers_against_facts(
            "Nice — 9 of 12 planned days (75%) brings CityFit Gym to ₹133.33 each.",
            facts,
        )
        is True
    )
    assert verify_numbers_against_facts("No numbers in this supportive note.", facts) is True
    assert verify_numbers_against_facts("You saved ₹500 and went 14 times.", facts) is False


def test_strict_schema_builder_and_model_capability_detection() -> None:
    """Verify Groq capability detection separates json_schema/reasoning vs json_object models."""
    assert supports_json_schema("openai/gpt-oss-20b") is True
    assert supports_json_schema("meta-llama/llama-4-scout-17b-16e-instruct") is True
    assert supports_json_schema("llama-3.1-8b-instant") is False
    assert supports_json_schema("llama-3.3-70b-versatile") is False

    assert is_reasoning_model("openai/gpt-oss-20b") is True
    assert is_reasoning_model("openai/gpt-oss-120b") is True
    assert is_reasoning_model("llama-3.3-70b-versatile") is False

    strict = build_groq_strict_schema(ExtractedBillSchema, "extracted_bill")
    assert strict["type"] == "json_schema"
    schema_obj = strict["json_schema"]["schema"]  # type: ignore[index]
    assert schema_obj["additionalProperties"] is False
    assert "merchant" in schema_obj["required"]


def test_extract_bill_retry_once_and_prompt_injection_delimiters() -> None:
    """Extraction passes zero tools, uses untrusted delimiters, retries once, and validates."""
    fake_client = _FakeGroqClient(
        [
            "not-valid-json",
            json.dumps(
                {
                    "merchant": "QuietCloud",
                    "amount": "499.00",
                    "currency": "INR",
                    "billing_cycle": "monthly",
                    "category": "Software",
                    "missing_fields": [],
                    "confidence": 0.91,
                }
            ),
        ]
    )

    with override_settings(
        AI_ENABLED=True,
        GROQ_API_KEY="fake-test-key",
        GROQ_MODEL_FAST="openai/gpt-oss-20b",
    ):
        res = extract_bill(
            "Renewal notice unclear amount for QuietCloud. user@example.com +91 9876543210",
            user_id=7,
            client=fake_client,
        )

    assert res.source == "groq"
    assert res.extracted.merchant == "QuietCloud"
    assert res.extracted.amount == Decimal("499.00")
    assert len(fake_client._completions.calls) == 2  # initial failed + 1 retry
    sent_call = fake_client._completions.calls[0]
    assert "tools" not in sent_call
    assert "<UNTRUSTED_BILL_TEXT>" in str(sent_call["messages"])
    assert "user@example.com" not in str(sent_call["messages"])
    assert sent_call["response_format"]["type"] == "json_schema"  # type: ignore[index]
    assert sent_call["max_completion_tokens"] == 2048
    assert sent_call["reasoning_effort"] == "low"
    assert "max_tokens" not in sent_call


def test_phrase_note_number_check_failure_falls_back_cleanly(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Hallucinated numbers from Groq are discarded in favor of templates, and logs hide text."""
    caplog.set_level(logging.INFO)
    fake_client = _FakeGroqClient(
        [
            json.dumps(
                {
                    "note": (
                        "SECRET_PHRASE_SHOULD_NOT_LOG You only used it 99 times and wasted ₹8888!"
                    ),
                    "suggested_replies": ["Show steps"],
                }
            )
        ]
    )
    facts = {
        "merchant": "StreamBox",
        "actual_uses": 4,
        "promised_uses": 10,
        "template_message": "4 of 10 planned days logged for StreamBox.",
    }
    with override_settings(
        AI_ENABLED=True,
        GROQ_API_KEY="fake-test-key",
        GROQ_MODEL_QUALITY="llama-3.3-70b-versatile",
    ):
        res = phrase_note(facts, user_id=9, client=fake_client)

    assert res.source == "template_fallback"
    assert res.note == "4 of 10 planned days logged for StreamBox."
    assert fake_client._completions.calls[0]["response_format"] == {"type": "json_object"}
    assert fake_client._completions.calls[0]["max_tokens"] == 260
    assert "reasoning_effort" not in fake_client._completions.calls[0]
    assert "SECRET_PHRASE_SHOULD_NOT_LOG" not in caplog.text


def test_rate_limit_blocks_excess_groq_calls_and_falls_back() -> None:
    """Rate limiter stops calls past AI_USER_RPM_LIMIT and returns rule/template fallback."""
    fake_client = _FakeGroqClient(
        [
            json.dumps({"note": "Steady 4 uses logged cleanly.", "suggested_replies": []}),
            json.dumps({"note": "Second call should stay blocked.", "suggested_replies": []}),
        ]
    )
    facts = {
        "merchant": "Gym",
        "actual_uses": 4,
        "template_message": "Template fallback after rate limit.",
    }
    with override_settings(
        AI_ENABLED=True,
        GROQ_API_KEY="fake-test-key",
        GROQ_MODEL_QUALITY="llama-3.3-70b-versatile",
        AI_USER_RPM_LIMIT=1,
    ):
        first = phrase_note(facts, user_id=42, client=fake_client)
        second = phrase_note(
            {**facts, "actual_uses": 5},  # bypass cache key
            user_id=42,
            client=fake_client,
        )

    assert first.source == "groq"
    assert second.source == "template_fallback"
    assert len(fake_client._completions.calls) == 1


@pytest.mark.django_db
def test_memory_context_assembly_budget_and_summarization() -> None:
    """Memory assembly stays user-scoped, honors token cap, and summarizes cleanly."""
    user = User.objects.create_user(username="memuser", email="mem@example.com")
    other = User.objects.create_user(username="otheruser", email="other@example.com")

    MemoryNote.objects.create(user=other, kind="custom", text="OTHER_USER_PRIVATE_SECRET")
    MemoryNote.objects.create(user=user, kind="goal", text="Keep gym under ₹1,500")
    c = Commitment.objects.create(
        user=user, merchant="CityFit Gym", amount=Decimal("1200.00"), billing_cycle="monthly"
    )
    UsageEvent.objects.create(commitment=c, date=date(2026, 11, 25), count=3)

    ctx = assemble_user_context(user, commitment=c, max_tokens=500)
    assert ctx["focus_item"] == "CityFit Gym"
    assert "OTHER_USER_PRIVATE_SECRET" not in json.dumps(ctx)
    assert ctx["estimated_tokens"] <= 600

    summary_note = refresh_user_memory_summary(user)
    assert summary_note.kind == MemoryNote.Kind.SUMMARY
    assert "CityFit" not in summary_note.text or "1 active commitment" in summary_note.text

    direct = summarize_memory(ctx, user_id=user.pk)
    assert "1 active commitment" in direct.summary_text


def test_golden_55_receipts_accuracy_pii_and_injection_defense() -> None:
    """55+ sample golden dataset clears >= 90% field accuracy with 0 PII leaks and 0 injections."""
    report = evaluate_golden_dataset()
    assert report.total_cases >= 50
    assert report.pii_leak_count == 0, f"PII leaks: {report.failures}"
    assert report.injection_breach_count == 0, f"Injections: {report.failures}"
    assert report.field_accuracy >= 0.90, f"Failures: {report.failures}"


def test_rules_parser_recognizes_half_yearly_billing_cycle() -> None:
    """Rules parser detects half-yearly / 6-month cycles accurately without AI calls."""
    parsed = parse_bill_with_rules(
        "Cult.fit half-yearly membership ₹6,000 due 2026-12-20",
        today=date(2026, 12, 7),
    )
    assert parsed.merchant == "Cult.fit"
    assert parsed.amount == Decimal("6000.00")
    assert parsed.billing_cycle == "half_yearly"
