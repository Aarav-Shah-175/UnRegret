"""Tests for Phase 6 read-only Gmail OAuth, Fernet crypto, sync parsing, expiry, revoke, delete."""

from __future__ import annotations

import base64
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from google.auth.exceptions import RefreshError

from gmail_sync.crypto import TokenCryptoError, decrypt_refresh_token, encrypt_refresh_token
from gmail_sync.models import GmailConnection
from gmail_sync.services import GMAIL_READONLY_SCOPE, sync_user_gmail
from ledger.models import Commitment

User = get_user_model()
TEST_FERNET_KEY = Fernet.generate_key().decode("utf-8")


def _b64url(raw_text: str) -> str:
    return base64.urlsafe_b64encode(raw_text.encode("utf-8")).decode("ascii").rstrip("=")


def _signed_in_client(email: str, *, age_confirmed: bool = True) -> tuple[Client, object]:
    client = Client()
    with override_settings(DEBUG=True):
        resp = client.post("/accounts/dev-login/", {"email": email})
        assert resp.status_code == 302
    user = User.objects.get(email=email)
    user.profile.onboarding_completed = True
    user.profile.age_confirmed = age_confirmed
    user.profile.save()
    return client, user


def _make_fake_gmail_service(
    messages_by_id: dict[str, dict[str, object]], *, list_error: Exception | None = None
) -> object:
    class _Exec:
        def __init__(self, fn):
            self._fn = fn

        def execute(self):
            return self._fn()

    class _MessagesResource:
        def list(self, **kwargs):
            def _do():
                if list_error is not None:
                    raise list_error
                assert kwargs.get("userId") == "me"
                return {"messages": [{"id": mid} for mid in messages_by_id]}

            return _Exec(_do)

        def get(self, **kwargs):
            def _do():
                return messages_by_id[kwargs["id"]]

            return _Exec(_do)

    class _UsersResource:
        def messages(self):
            return _MessagesResource()

    return SimpleNamespace(users=lambda: _UsersResource())


def test_fernet_crypto_roundtrip_and_missing_key_rejected() -> None:
    """Refresh tokens encrypt/decrypt cleanly and reject missing or invalid keys."""
    with override_settings(FERNET_KEY=TEST_FERNET_KEY):
        ciphertext = encrypt_refresh_token("1//secret-refresh-token")
        assert b"secret-refresh-token" not in ciphertext
        assert decrypt_refresh_token(ciphertext) == "1//secret-refresh-token"

    with override_settings(FERNET_KEY=""):
        with pytest.raises(TokenCryptoError):
            encrypt_refresh_token("1//secret-refresh-token")

    with override_settings(FERNET_KEY=TEST_FERNET_KEY):
        with pytest.raises(TokenCryptoError):
            decrypt_refresh_token(b"not-a-valid-fernet-token")


@pytest.mark.django_db
def test_gmail_requires_flag_and_adult_confirmation() -> None:
    """Gmail OAuth and sync stay blocked when GMAIL_ENABLED=False or user is under 18."""
    under18_client, under18_user = _signed_in_client("minor@example.com", age_confirmed=False)

    with override_settings(
        GMAIL_ENABLED=False,
        FERNET_KEY=TEST_FERNET_KEY,
        GOOGLE_CLIENT_ID="cid",
        GOOGLE_CLIENT_SECRET="sec",
    ):
        assert under18_client.post("/gmail/start/").status_code == 302
        connect_html = under18_client.get("/gmail/connect/").content.decode("utf-8")
        assert "Optional Gmail sync is unavailable right now." in connect_html

    with override_settings(
        GMAIL_ENABLED=True,
        FERNET_KEY=TEST_FERNET_KEY,
        GOOGLE_CLIENT_ID="cid",
        GOOGLE_CLIENT_SECRET="sec",
    ):
        assert under18_client.post("/gmail/start/").status_code == 302
        assert not GmailConnection.objects.filter(user=under18_user).exists()
        under18_html = under18_client.get("/gmail/connect/").content.decode("utf-8")
        assert "18+ confirmation is not checked" in under18_html


@pytest.mark.django_db
def test_oauth_start_and_callback_encrypt_token_and_enforce_state() -> None:
    """Incremental consent requests only gmail.readonly, checks state, and stores Fernet token."""
    client, user = _signed_in_client("adult@example.com", age_confirmed=True)

    fake_creds = SimpleNamespace(
        refresh_token="1//fresh-google-refresh",
        scopes=[GMAIL_READONLY_SCOPE],
    )
    fake_flow = SimpleNamespace(
        redirect_uri="",
        code_verifier="pkce-verifier-123",
        authorization_url=lambda **kw: (
            "https://accounts.google.com/o/oauth2/auth?state=state-xyz",
            "state-xyz",
        ),
        fetch_token=lambda **kw: None,
        credentials=fake_creds,
    )

    with (
        override_settings(
            GMAIL_ENABLED=True,
            FERNET_KEY=TEST_FERNET_KEY,
            GOOGLE_CLIENT_ID="cid",
            GOOGLE_CLIENT_SECRET="sec",
        ),
        patch("gmail_sync.services.Flow.from_client_config", return_value=fake_flow) as flow_cls,
    ):
        start_resp = client.post("/gmail/start/")
        assert start_resp.status_code == 302
        assert "accounts.google.com" in start_resp.url
        _, kwargs = flow_cls.call_args
        assert kwargs["scopes"] == [GMAIL_READONLY_SCOPE]

        # Bad CSRF state must fail cleanly without creating connection
        bad_cb = client.get("/gmail/callback/?state=wrong-state&code=abc")
        assert bad_cb.status_code == 302
        assert not GmailConnection.objects.filter(user=user).exists()

        # Re-start and complete valid callback
        client.post("/gmail/start/")
        ok_cb = client.get("/gmail/callback/?state=state-xyz&code=valid-code")
        assert ok_cb.status_code == 302

    conn = GmailConnection.objects.get(user=user)
    assert conn.status == GmailConnection.Status.CONNECTED
    assert conn.scope == GMAIL_READONLY_SCOPE
    assert b"fresh-google-refresh" not in bytes(conn.encrypted_refresh_token)
    with override_settings(FERNET_KEY=TEST_FERNET_KEY):
        assert decrypt_refresh_token(conn.encrypted_refresh_token) == "1//fresh-google-refresh"


@pytest.mark.django_db
def test_complete_oauth_accepts_incremental_scopes_and_requires_gmail_readonly() -> None:
    """Callback accepts incremental openid/email/profile + gmail.readonly and checks scope."""
    import json

    import requests

    from gmail_sync.services import GmailPermissionError, complete_gmail_oauth

    _, user = _signed_in_client("incremental@example.com", age_confirmed=True)

    class _FakeTokenResponse(requests.Response):
        def __init__(self, payload: dict[str, object], req: requests.PreparedRequest) -> None:
            super().__init__()
            self.status_code = 200
            self.request = req
            self._content = json.dumps(payload).encode("utf-8")
            self.headers["Content-Type"] = "application/json"

    class _FakeAdapter(requests.adapters.BaseAdapter):
        def __init__(self, scope_str: str) -> None:
            self.scope_str = scope_str

        def send(self, request: requests.PreparedRequest, **kwargs: object) -> requests.Response:
            return _FakeTokenResponse(
                {
                    "access_token": "ya29.fake",
                    "refresh_token": "1//incremental-refresh",
                    "expires_in": 3600,
                    "token_type": "Bearer",
                    "scope": self.scope_str,
                },
                request,
            )

        def close(self) -> None:
            return None

    from google_auth_oauthlib.flow import Flow

    real_from_client_config = Flow.from_client_config

    def _patched_flow_with_scope(scope_str: str):
        def _factory(*args, **kwargs):
            flow = real_from_client_config(*args, **kwargs)
            flow.oauth2session.mount("https://", _FakeAdapter(scope_str))
            return flow

        return _factory

    with override_settings(
        GMAIL_ENABLED=True,
        FERNET_KEY=TEST_FERNET_KEY,
        GOOGLE_CLIENT_ID="cid",
        GOOGLE_CLIENT_SECRET="sec",
    ):
        # 1. Incremental consent returning union of sign-in scopes + gmail.readonly must succeed
        with patch(
            "gmail_sync.services.Flow.from_client_config",
            side_effect=_patched_flow_with_scope(
                "openid https://www.googleapis.com/auth/userinfo.email "
                "https://www.googleapis.com/auth/userinfo.profile "
                f"{GMAIL_READONLY_SCOPE}"
            ),
        ):
            conn = complete_gmail_oauth(
                user,
                authorization_response="https://unregret.example/gmail/callback/?state=s1&code=c1",
                expected_state="s1",
                received_state="s1",
                redirect_uri="https://unregret.example/gmail/callback/",
                code_verifier="v" * 50,
                allow_insecure_http=False,
            )
            assert conn.status == GmailConnection.Status.CONNECTED
            assert GMAIL_READONLY_SCOPE in conn.scope.split()

        # 2. Granular consent with gmail.readonly unchecked must reject cleanly
        conn.delete()
        with (
            patch(
                "gmail_sync.services.Flow.from_client_config",
                side_effect=_patched_flow_with_scope(
                    "openid https://www.googleapis.com/auth/userinfo.email"
                ),
            ),
            pytest.raises(GmailPermissionError),
        ):
            complete_gmail_oauth(
                user,
                authorization_response="https://unregret.example/gmail/callback/?state=s2&code=c2",
                expected_state="s2",
                received_state="s2",
                redirect_uri="https://unregret.example/gmail/callback/",
                code_verifier="v" * 50,
                allow_insecure_http=False,
            )
        assert not GmailConnection.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_gmail_sync_parses_redacted_receipts_discards_body_and_deduplicates() -> None:
    """Sync stores only extracted drafts + <=200 char redacted snippet, never raw bodies."""
    client, user = _signed_in_client("syncer@example.com", age_confirmed=True)
    with override_settings(FERNET_KEY=TEST_FERNET_KEY):
        GmailConnection.objects.create(
            user=user,
            encrypted_refresh_token=encrypt_refresh_token("1//valid-tok"),
            scope=GMAIL_READONLY_SCOPE,
            status=GmailConnection.Status.CONNECTED,
        )

    streambox_body = (
        "Receipt from StreamBox Cinema — ₹649/month billed on Dec 19, 2026. "
        "Cancel before Dec 18, 2026. Email: alice@example.com "
        "Phone: +91 9876543210. Card 4111 2222 3333 4444. " + ("PRIVATE_FULL_BODY_MARKER " * 15)
    )
    fake_messages = {
        "msg-101": {
            "id": "msg-101",
            "payload": {
                "headers": [
                    {"name": "From", "value": "Billing Team <alerts@streambox.example>"},
                    {"name": "Subject", "value": "Your StreamBox Cinema receipt"},
                ],
                "parts": [
                    {
                        "mimeType": "text/plain",
                        "body": {"data": _b64url(streambox_body)},
                    }
                ],
            },
        },
        "msg-102": {
            "id": "msg-102",
            "payload": {
                "headers": [
                    {"name": "From", "value": "no-reply@spotify.com"},
                    {"name": "Subject", "value": "Spotify Premium renewal"},
                ],
                "mimeType": "text/html",
                "body": {
                    "data": _b64url(
                        "<html><body><p>Spotify ₹119/month billed 2026-12-10</p></body></html>"
                    )
                },
            },
        },
    }
    fake_service = _make_fake_gmail_service(fake_messages)

    with override_settings(GMAIL_ENABLED=True, AI_ENABLED=False):
        outcome1 = sync_user_gmail(user, service=fake_service)
        outcome2 = sync_user_gmail(user, service=fake_service)

    assert outcome1.queued_count == 2
    assert outcome1.skipped_duplicates == 0
    assert outcome2.queued_count == 0
    assert outcome2.skipped_duplicates == 2

    sb = Commitment.objects.get(user=user, source_message_id="msg-101")
    assert sb.confirmed is False
    assert sb.source == Commitment.Source.GMAIL
    assert sb.merchant == "StreamBox Cinema"
    assert sb.amount == Decimal("649.00")
    assert sb.sender_domain == "streambox.example"
    assert len(sb.evidence_snippet) <= 200
    assert "alice@example.com" not in sb.evidence_snippet
    assert "9876543210" not in sb.evidence_snippet
    assert "PRIVATE_FULL_BODY_MARKER" not in sb.evidence_snippet

    sp = Commitment.objects.get(user=user, source_message_id="msg-102")
    assert sp.merchant == "Spotify"
    assert sp.sender_domain == "spotify.com"

    # Unconfirmed items must appear in /check/, NOT in /ledger/
    check_html = client.get("/check/").content.decode("utf-8")
    assert "StreamBox Cinema" in check_html
    assert "streambox.example" in check_html
    assert "StreamBox Cinema" not in client.get("/ledger/").content.decode("utf-8")


@pytest.mark.django_db
def test_expired_gmail_grant_shows_reconnect_and_keeps_app_working() -> None:
    """Token expiry marks GmailConnection expired gracefully without breaking the app."""
    client, user = _signed_in_client("expired@example.com", age_confirmed=True)
    with override_settings(FERNET_KEY=TEST_FERNET_KEY):
        GmailConnection.objects.create(
            user=user,
            encrypted_refresh_token=encrypt_refresh_token("1//expired-tok"),
            scope=GMAIL_READONLY_SCOPE,
            status=GmailConnection.Status.CONNECTED,
        )

    broken_service = _make_fake_gmail_service({}, list_error=RefreshError("Token revoked"))
    with override_settings(GMAIL_ENABLED=True):
        outcome = sync_user_gmail(user, service=broken_service)

    assert outcome.token_expired is True
    conn = GmailConnection.objects.get(user=user)
    assert conn.status == GmailConnection.Status.EXPIRED

    with override_settings(GMAIL_ENABLED=True):
        connect_html = client.get("/gmail/connect/").content.decode("utf-8")
        assert "Reconnect" in connect_html
        # Manual ledger still works cleanly
        assert client.get("/ledger/").status_code == 200


@pytest.mark.django_db
def test_disconnect_and_delete_all_gmail_data_preserve_manual_items() -> None:
    """Disconnect wipes encrypted token; delete-data removes only Gmail data for request.user."""
    client_a, user_a = _signed_in_client("clean_a@example.com", age_confirmed=True)
    _, user_b = _signed_in_client("clean_b@example.com", age_confirmed=True)

    with override_settings(FERNET_KEY=TEST_FERNET_KEY):
        GmailConnection.objects.create(
            user=user_a,
            encrypted_refresh_token=encrypt_refresh_token("1//token-a"),
            scope=GMAIL_READONLY_SCOPE,
            status=GmailConnection.Status.CONNECTED,
        )
        GmailConnection.objects.create(
            user=user_b,
            encrypted_refresh_token=encrypt_refresh_token("1//token-b"),
            scope=GMAIL_READONLY_SCOPE,
            status=GmailConnection.Status.CONNECTED,
        )

    manual_a = Commitment.objects.create(
        user=user_a, merchant="ManualGym", amount=Decimal("1000"), source=Commitment.Source.MANUAL
    )
    Commitment.objects.create(
        user=user_a,
        merchant="GmailApp",
        amount=Decimal("500"),
        source=Commitment.Source.GMAIL,
        source_message_id="g-1",
    )
    Commitment.objects.create(
        user=user_b,
        merchant="UserBGmail",
        amount=Decimal("700"),
        source=Commitment.Source.GMAIL,
        source_message_id="g-b",
    )

    with (
        override_settings(FERNET_KEY=TEST_FERNET_KEY),
        patch("gmail_sync.services._revoke_token_at_google", return_value=True) as revoke_mock,
    ):
        disc_resp = client_a.post("/gmail/disconnect/")
        assert disc_resp.status_code == 302
        revoke_mock.assert_called_once_with("1//token-a")

    conn_a = GmailConnection.objects.get(user=user_a)
    assert conn_a.status == GmailConnection.Status.REVOKED
    assert bytes(conn_a.encrypted_refresh_token) == b""

    with patch("gmail_sync.services._revoke_token_at_google", return_value=True):
        del_resp = client_a.post("/gmail/delete-data/")
        assert del_resp.status_code == 302

    assert not GmailConnection.objects.filter(user=user_a).exists()
    assert not Commitment.objects.filter(user=user_a, source=Commitment.Source.GMAIL).exists()
    assert Commitment.objects.filter(pk=manual_a.pk).exists()
    # User B's connection and Gmail items stay completely untouched
    assert GmailConnection.objects.filter(user=user_b).exists()
    assert Commitment.objects.filter(user=user_b, source=Commitment.Source.GMAIL).exists()
