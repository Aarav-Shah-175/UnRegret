"""Integration, redaction-in-DB, queue, memory CRUD, and cross-user isolation tests for Phase 5."""

from __future__ import annotations

import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, override_settings

from ai.models import AiNote, MemoryNote
from ledger.models import Commitment

User = get_user_model()


def _signed_in_client(email: str) -> tuple[Client, object]:
    client = Client()
    with override_settings(DEBUG=True):
        resp = client.post("/accounts/dev-login/", {"email": email})
        assert resp.status_code == 302
    user = User.objects.get(email=email)
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    return client, user


@pytest.fixture(autouse=True)
def _flush_cache() -> None:
    cache.clear()


@pytest.mark.django_db
def test_queue_and_memory_require_authentication(client: Client) -> None:
    """Anonymous requests redirect cleanly to login."""
    assert client.get("/check/").status_code == 302
    assert client.post("/check/paste/", {"receipt_text": "Netflix ₹649"}).status_code == 302
    assert client.get("/memory/").status_code == 302


@pytest.mark.django_db
@override_settings(AI_ENABLED=False, GMAIL_ENABLED=False)
def test_paste_receipt_redacts_pii_queues_unconfirmed_and_confirms_or_dismisses() -> None:
    """Pasting strips PII, never saves active commitment until Confirm, and routes to promise."""
    client, user = _signed_in_client("paste@example.com")

    raw_pii_text = (
        "Receipt from StreamBox Cinema — ₹649/month billed Dec 19, 2026. "
        "Cancel before Dec 18, 2026. Contact billing@userdomain.com or +91 9876543210. "
        "Card 4111 2222 3333 4444. Address: 42 MG Road, Bengaluru."
    )
    paste_resp = client.post("/check/paste/", {"receipt_text": raw_pii_text})
    assert paste_resp.status_code == 302
    assert paste_resp.url == "/check/"

    draft = Commitment.objects.get(user=user, merchant="StreamBox Cinema")
    assert draft.confirmed is False
    assert draft.source == Commitment.Source.PASTED
    assert draft.amount == Decimal("649.00")
    assert len(draft.evidence_snippet) <= 200
    assert "billing@userdomain.com" not in draft.evidence_snippet
    assert "9876543210" not in draft.evidence_snippet
    assert "4111" not in draft.evidence_snippet
    assert "42 MG Road" not in draft.evidence_snippet

    # Consume queue redirect flash message on /check/ and verify pending card is shown there
    queue_html = client.get("/check/").content.decode("utf-8")
    assert "StreamBox Cinema" in queue_html

    # Before confirming, item must NOT appear in real Regret Ledger!
    ledger_before = client.get("/ledger/").content.decode("utf-8")
    assert "All (0)" in ledger_before
    assert "StreamBox Cinema" not in ledger_before

    # Confirm promotes item and redirects recurring item to monthly goal prompt
    confirm_resp = client.post(f"/check/{draft.pk}/confirm/")
    assert confirm_resp.status_code == 302
    assert confirm_resp.url == f"/ledger/{draft.pk}/promise/"
    draft.refresh_from_db()
    assert draft.confirmed is True
    assert "StreamBox Cinema" in client.get("/ledger/").content.decode("utf-8")

    # Test Edit & Not mine flows on additional pasted items
    client.post("/check/paste/", {"receipt_text": "Spotify Rs. 119 monthly billed"})
    spotify_draft = Commitment.objects.get(user=user, merchant="Spotify", confirmed=False)
    edit_resp = client.post(
        f"/check/{spotify_draft.pk}/edit/",
        {
            "merchant": "Spotify Duo",
            "category": "Streaming",
            "amount": "149.00",
            "currency": "INR",
            "billing_cycle": "monthly",
            "status": "active",
        },
    )
    assert edit_resp.status_code == 302
    assert edit_resp.url == f"/ledger/{spotify_draft.pk}/promise/"
    spotify_draft.refresh_from_db()
    assert spotify_draft.confirmed is True
    assert spotify_draft.merchant == "Spotify Duo"

    client.post("/check/paste/", {"receipt_text": "Invoice from MistakeCo $15/mo"})
    mistake = Commitment.objects.get(user=user, merchant="MistakeCo", confirmed=False)
    dismiss_resp = client.post(
        f"/check/{mistake.pk}/dismiss/",
        HTTP_HX_REQUEST="true",
    )
    assert dismiss_resp.status_code == 200
    assert "Not mine" in dismiss_resp.content.decode("utf-8")
    assert not Commitment.objects.filter(pk=mistake.pk).exists()


@pytest.mark.django_db
def test_what_i_remember_crud_and_summarization() -> None:
    """User can view, add, edit, delete MemoryNotes and trigger rolling summarization."""
    client, user = _signed_in_client("mem_ui@example.com")

    add_resp = client.post(
        "/memory/",
        {
            "kind": "goal",
            "text": "Keep streaming under ₹1,000. Call me on +91 9876543210",
        },
    )
    assert add_resp.status_code == 302
    note = MemoryNote.objects.get(user=user, kind="goal")
    assert "9876543210" not in note.text  # PII redacted on save

    edit_resp = client.post(
        f"/memory/{note.pk}/edit/",
        {"kind": "preference", "text": "Prefer student discounts cleanly"},
    )
    assert edit_resp.status_code == 302
    note.refresh_from_db()
    assert note.kind == "preference"
    assert note.text == "Prefer student discounts cleanly"

    sum_resp = client.post("/memory/summarize/")
    assert sum_resp.status_code == 302
    assert MemoryNote.objects.filter(user=user, kind=MemoryNote.Kind.SUMMARY).count() == 1

    del_resp = client.post(f"/memory/{note.pk}/delete/")
    assert del_resp.status_code == 302
    assert not MemoryNote.objects.filter(pk=note.pk).exists()


@pytest.mark.django_db
def test_note_reply_routes_through_gateway_when_ai_enabled() -> None:
    """Detail scoped question invokes gateway phrase_note when AI_ENABLED=True and saves AiNote."""
    client, user = _signed_in_client("aichat@example.com")
    item = Commitment.objects.create(
        user=user,
        merchant="CityFit Gym",
        category="Fitness",
        amount=Decimal("1200.00"),
        billing_cycle="monthly",
    )

    fake_response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=json.dumps(
                        {
                            "note": (
                                "With ₹1,200 per use so far, a small trial goal helps "
                                "measure value."
                            ),
                            "suggested_replies": ["Set a goal"],
                        }
                    )
                )
            )
        ],
        usage=SimpleNamespace(total_tokens=90),
    )

    with (
        override_settings(
            AI_ENABLED=True,
            GROQ_API_KEY="fake-key",
            GROQ_MODEL_QUALITY="llama-3.3-70b-versatile",
        ),
        patch("ai.gateway._get_groq_client") as mock_client_factory,
    ):
        mock_client = mock_client_factory.return_value
        mock_client.chat.completions.create.return_value = fake_response

        resp = client.post(
            f"/ledger/{item.pk}/note-reply/",
            {"question": "Should I keep this?"},
            HTTP_HX_REQUEST="true",
        )
        assert resp.status_code == 200
        assert "₹1,200 per use" in resp.content.decode("utf-8")
        assert mock_client.chat.completions.create.called

    # Non-question check still allows AiNote caching directly through service
    assert (
        AiNote.objects.filter(commitment=item).count() == 0
    )  # questions aren't stored as static note


@pytest.mark.django_db
def test_phase5_cross_user_isolation() -> None:
    """User B gets 404 on User A's pending queue drafts and saved memory notes."""
    _, user_a = _signed_in_client("a_p5@example.com")
    client_b, _ = _signed_in_client("b_p5@example.com")

    draft_a = Commitment.objects.create(
        user=user_a,
        merchant="PrivateBill",
        amount=Decimal("500.00"),
        billing_cycle="monthly",
        confirmed=False,
        source=Commitment.Source.PASTED,
    )
    mem_a = MemoryNote.objects.create(user=user_a, kind="custom", text="User A secret memory")

    assert "PrivateBill" not in client_b.get("/check/").content.decode("utf-8")
    assert "User A secret memory" not in client_b.get("/memory/").content.decode("utf-8")

    assert client_b.post(f"/check/{draft_a.pk}/confirm/").status_code == 404
    assert client_b.get(f"/check/{draft_a.pk}/edit/").status_code == 404
    assert client_b.post(f"/check/{draft_a.pk}/dismiss/").status_code == 404
    assert (
        client_b.post(f"/memory/{mem_a.pk}/edit/", {"kind": "custom", "text": "Hacked"}).status_code
        == 404
    )
    assert client_b.post(f"/memory/{mem_a.pk}/delete/").status_code == 404

    draft_a.refresh_from_db()
    mem_a.refresh_from_db()
    assert draft_a.confirmed is False
    assert mem_a.text == "User A secret memory"
