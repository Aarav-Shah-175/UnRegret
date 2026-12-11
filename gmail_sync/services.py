"""Business logic services for incremental Gmail OAuth, read-only sync, revoke, and delete."""

from __future__ import annotations

import base64
import html
import logging
import os
import re
import secrets
import urllib.parse
import urllib.request
from dataclasses import dataclass
from decimal import Decimal
from email.utils import parseaddr
from typing import Any

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction
from django.utils import timezone
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from accounts.services import get_or_create_profile
from ai.gateway import extract_bill
from gmail_sync.crypto import TokenCryptoError, decrypt_refresh_token, encrypt_refresh_token
from gmail_sync.models import GmailConnection
from ledger.models import Commitment

logger = logging.getLogger(__name__)

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_SCOPES = [GMAIL_READONLY_SCOPE]
GMAIL_BILL_QUERY = (
    "newer_than:90d (subscription OR renewal OR invoice OR receipt OR billing "
    'OR membership OR trial OR "auto-debit")'
)
GOOGLE_TOKEN_URI = "https://oauth2.googleapis.com/token"  # noqa: S105
GOOGLE_AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
GOOGLE_REVOKE_URI = "https://oauth2.googleapis.com/revoke"

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_STYLE_SCRIPT_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)


class GmailConfigurationError(RuntimeError):
    """Raised when GMAIL_ENABLED or OAuth client keys are unavailable."""


class GmailPermissionError(RuntimeError):
    """Raised when an under-18 user attempts Gmail connection."""


class GmailTokenExpiredError(RuntimeError):
    """Raised when Gmail refresh token is missing, invalid, or revoked."""


@dataclass(frozen=True)
class GmailSyncOutcome:
    """Summary returned after syncing a user's Gmail inbox into 'Check these'."""

    queued_count: int
    skipped_duplicates: int
    scanned_messages: int
    token_expired: bool
    status_message: str


def ensure_gmail_allowed_for_user(user: AbstractBaseUser) -> None:
    """Verify global GMAIL_ENABLED flag and 18+ age confirmation on the user profile."""
    if not getattr(settings, "GMAIL_ENABLED", False):
        raise GmailConfigurationError(
            "Optional Gmail sync is currently turned off (GMAIL_ENABLED=false)."
        )
    profile = get_or_create_profile(user)
    if not profile.can_connect_gmail:
        raise GmailPermissionError(
            "Gmail connection is available only after confirming 18+ in onboarding or Settings."
        )


def _get_google_client_credentials(message: str) -> tuple[str, str]:
    client_id = str(getattr(settings, "GOOGLE_CLIENT_ID", "") or "").strip()
    client_secret = str(getattr(settings, "GOOGLE_CLIENT_SECRET", "") or "").strip()
    if not client_id or not client_secret:
        raise GmailConfigurationError(message)
    return client_id, client_secret


def _build_client_config(redirect_uri: str) -> dict[str, object]:
    client_id, client_secret = _get_google_client_credentials(
        "GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET must be set before connecting Gmail."
    )
    return {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": GOOGLE_AUTH_URI,
            "token_uri": GOOGLE_TOKEN_URI,
            "redirect_uris": [redirect_uri],
        }
    }


def _maybe_enable_dev_http(allow_insecure_http: bool) -> None:
    if allow_insecure_http and getattr(settings, "DEBUG", False):
        os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")


def start_gmail_oauth(
    user: AbstractBaseUser,
    *,
    redirect_uri: str,
    allow_insecure_http: bool = False,
) -> tuple[str, str, str | None]:
    """Start incremental read-only Gmail consent and return ``(auth_url, state, code_verifier)``."""
    ensure_gmail_allowed_for_user(user)
    # Fail fast if FERNET_KEY is missing so user isn't sent to Google before we can encrypt tokens
    encrypt_refresh_token("validation-check-token")  # noqa: S106
    client_config = _build_client_config(redirect_uri)
    _maybe_enable_dev_http(allow_insecure_http)

    flow = Flow.from_client_config(client_config=client_config, scopes=GMAIL_SCOPES)
    flow.redirect_uri = redirect_uri

    auth_kwargs: dict[str, object] = {
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
    }
    user_email = str(getattr(user, "email", "") or "").strip()
    if user_email:
        auth_kwargs["login_hint"] = user_email

    auth_url, state = flow.authorization_url(**auth_kwargs)
    code_verifier = getattr(flow, "code_verifier", None)
    return str(auth_url), str(state), str(code_verifier) if code_verifier else None


@transaction.atomic
def complete_gmail_oauth(
    user: AbstractBaseUser,
    *,
    authorization_response: str,
    expected_state: str,
    received_state: str,
    redirect_uri: str,
    code_verifier: str | None = None,
    allow_insecure_http: bool = False,
) -> GmailConnection:
    """Exchange OAuth callback code for tokens and encrypt the refresh token at rest."""
    ensure_gmail_allowed_for_user(user)
    if not expected_state or not secrets.compare_digest(expected_state, received_state):
        raise GmailPermissionError("OAuth state mismatch. Please start connecting Gmail again.")

    client_config = _build_client_config(redirect_uri)
    _maybe_enable_dev_http(allow_insecure_http)

    # Incremental consent (`include_granted_scopes="true"`) returns prior sign-in
    # scopes (openid/email/profile) alongside gmail.readonly; pass scopes=None on
    # callback so oauthlib does not fail with Warning("Scope has changed..."),
    # then explicitly verify GMAIL_READONLY_SCOPE was granted before saving.
    flow_kwargs: dict[str, object] = {
        "client_config": client_config,
        "scopes": None,
        "state": expected_state,
    }
    if code_verifier is not None:
        flow_kwargs["code_verifier"] = code_verifier

    flow = Flow.from_client_config(**flow_kwargs)
    flow.redirect_uri = redirect_uri
    flow.fetch_token(authorization_response=authorization_response)
    creds = flow.credentials

    raw_granted = getattr(creds, "granted_scopes", None) or getattr(creds, "scopes", None) or []
    granted_scopes = sorted({str(s).strip() for s in raw_granted if str(s).strip()})
    if GMAIL_READONLY_SCOPE not in granted_scopes:
        raise GmailPermissionError(
            "Google did not grant read-only Gmail access (gmail.readonly). "
            "Please check the Gmail box on Google's consent screen to connect."
        )

    refresh_token = getattr(creds, "refresh_token", None)
    existing = GmailConnection.objects.filter(user=user).first()
    if not refresh_token and (existing is None or not existing.encrypted_refresh_token):
        raise GmailTokenExpiredError(
            "Google did not return a refresh token. "
            "Please click Connect Gmail again and allow offline access."
        )

    conn, _ = GmailConnection.objects.get_or_create(user=user)
    if refresh_token:
        conn.encrypted_refresh_token = encrypt_refresh_token(str(refresh_token))

    conn.scope = " ".join(granted_scopes)
    conn.status = GmailConnection.Status.CONNECTED
    conn.save()
    return conn


def get_connection_for_user(user: AbstractBaseUser) -> GmailConnection | None:
    """Fetch the user's GmailConnection record if one exists."""
    return GmailConnection.objects.filter(user=user).first()


def _build_gmail_service(conn: GmailConnection) -> Any:
    client_id, client_secret = _get_google_client_credentials(
        "Google OAuth client keys are not configured."
    )

    try:
        refresh_token = decrypt_refresh_token(conn.encrypted_refresh_token)
    except TokenCryptoError as exc:
        raise GmailTokenExpiredError(str(exc)) from exc

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri=GOOGLE_TOKEN_URI,
        client_id=client_id,
        client_secret=client_secret,
        scopes=GMAIL_SCOPES,
    )
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def _extract_sender_domain(from_header: str) -> str:
    _, email_addr = parseaddr(from_header or "")
    if "@" not in email_addr:
        return "gmail"
    return email_addr.split("@", 1)[1].strip().lower()[:120] or "gmail"


def _decode_b64_part(raw_data: str) -> str:
    if not raw_data:
        return ""
    padded = raw_data + "=" * (-len(raw_data) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return ""


def _html_to_text(raw_html: str) -> str:
    stripped = _STYLE_SCRIPT_RE.sub(" ", raw_html)
    stripped = _HTML_TAG_RE.sub(" ", stripped)
    return re.sub(r"\s+", " ", html.unescape(stripped)).strip()


def extract_transient_email_text(payload: dict[str, Any] | None) -> str:
    """Extract readable text transiently in memory (preferring text/plain) without storing body."""
    if not payload:
        return ""

    plain_chunks: list[str] = []
    html_chunks: list[str] = []

    def _walk(node: dict[str, Any]) -> None:
        mime = str(node.get("mimeType") or "").lower()
        body = node.get("body") or {}
        data = body.get("data") if isinstance(body, dict) else None
        if isinstance(data, str) and data:
            decoded = _decode_b64_part(data)
            if mime == "text/plain":
                plain_chunks.append(decoded)
            elif mime == "text/html":
                html_chunks.append(_html_to_text(decoded))
        parts = node.get("parts")
        if isinstance(parts, list):
            for child in parts:
                if isinstance(child, dict):
                    _walk(child)

    _walk(payload)
    chosen = "\n".join(plain_chunks).strip() or "\n".join(html_chunks).strip()
    return chosen[:2000]


def _get_header_value(headers: list[dict[str, Any]], name: str) -> str:
    target = name.lower()
    for hdr in headers:
        if str(hdr.get("name") or "").lower() == target:
            return str(hdr.get("value") or "")
    return ""


def sync_user_gmail(
    user: AbstractBaseUser,
    *,
    max_results: int = 25,
    service: Any | None = None,
) -> GmailSyncOutcome:
    """Scan read-only Gmail, queue redacted bills into 'Check these', and drop bodies."""
    ensure_gmail_allowed_for_user(user)
    conn = get_connection_for_user(user)
    if conn is None or conn.status != GmailConnection.Status.CONNECTED:
        return GmailSyncOutcome(
            queued_count=0,
            skipped_duplicates=0,
            scanned_messages=0,
            token_expired=(conn is not None and conn.status == GmailConnection.Status.EXPIRED),
            status_message="Gmail is not connected. Connect Gmail or paste receipts anytime.",
        )

    profile = get_or_create_profile(user)
    try:
        gmail_service = service or _build_gmail_service(conn)
        list_resp = (
            gmail_service.users()
            .messages()
            .list(userId="me", q=GMAIL_BILL_QUERY, maxResults=max_results)
            .execute()
        )
        raw_refs = list_resp.get("messages") or []
    except (GmailTokenExpiredError, RefreshError) as exc:
        logger.warning("gmail_sync_token_expired user_id=%s err=%s", user.pk, type(exc).__name__)
        conn.status = GmailConnection.Status.EXPIRED
        conn.save(update_fields=["status", "updated_at"])
        return GmailSyncOutcome(
            queued_count=0,
            skipped_duplicates=0,
            scanned_messages=0,
            token_expired=True,
            status_message=(
                "Your Gmail access expired or was revoked. Tap Reconnect Gmail when ready — "
                "your existing ledger keeps working."
            ),
        )
    except HttpError as exc:
        status_code = getattr(exc.resp, "status", None) if hasattr(exc, "resp") else None
        logger.warning("gmail_sync_http_error user_id=%s status=%s", user.pk, status_code)
        if status_code in (401, 403):
            conn.status = GmailConnection.Status.EXPIRED
            conn.save(update_fields=["status", "updated_at"])
            return GmailSyncOutcome(
                queued_count=0,
                skipped_duplicates=0,
                scanned_messages=0,
                token_expired=True,
                status_message="Your Gmail permission expired. Please reconnect read-only Gmail.",
            )
        return GmailSyncOutcome(
            queued_count=0,
            skipped_duplicates=0,
            scanned_messages=0,
            token_expired=False,
            status_message="Could not reach Gmail right now — try again in a moment.",
        )

    message_ids = [str(ref["id"]) for ref in raw_refs if isinstance(ref, dict) and ref.get("id")]
    existing_ids = set(
        Commitment.objects.filter(
            user=user,
            source_message_id__in=message_ids,
        ).values_list("source_message_id", flat=True)
    )

    queued_count = 0
    skipped_duplicates = 0
    valid_cycles = {choice for choice, _ in Commitment.BillingCycle.choices}

    for msg_id in message_ids:
        if msg_id in existing_ids:
            skipped_duplicates += 1
            continue

        try:
            msg = (
                gmail_service.users()
                .messages()
                .get(userId="me", id=msg_id, format="full")
                .execute()
            )
        except (RefreshError, HttpError) as exc:
            status_code = getattr(exc.resp, "status", None) if hasattr(exc, "resp") else None
            logger.warning("gmail_get_error user_id=%s status=%s", user.pk, status_code)
            if isinstance(exc, RefreshError) or status_code in (401, 403):
                conn.status = GmailConnection.Status.EXPIRED
                conn.save(update_fields=["status", "updated_at"])
                return GmailSyncOutcome(
                    queued_count=queued_count,
                    skipped_duplicates=skipped_duplicates,
                    scanned_messages=len(message_ids),
                    token_expired=True,
                    status_message="Your Gmail access expired mid-sync. Reconnect Gmail to finish.",
                )
            continue

        payload = msg.get("payload") if isinstance(msg, dict) else {}
        headers = payload.get("headers") if isinstance(payload, dict) else []
        header_list = headers if isinstance(headers, list) else []

        from_hdr = _get_header_value(header_list, "From")
        subject = _get_header_value(header_list, "Subject")
        sender_domain = _extract_sender_domain(from_hdr)

        transient_body = extract_transient_email_text(
            payload if isinstance(payload, dict) else None
        )
        combined = f"Subject: {subject}\n{transient_body}" if subject else transient_body
        if not combined.strip():
            combined = str(msg.get("snippet") or "")

        extraction = extract_bill(combined, user_id=user.pk)
        ext = extraction.extracted
        cycle = (
            ext.billing_cycle
            if ext.billing_cycle in valid_cycles
            else Commitment.BillingCycle.MONTHLY
        )
        amount = ext.amount if ext.amount is not None else Decimal("0.00")

        Commitment.objects.create(
            user=user,
            merchant=(ext.merchant or "Unidentified Merchant")[:120],
            category=(ext.category or "Other")[:64],
            amount=amount,
            currency=ext.currency or profile.currency,
            billing_cycle=cycle,
            next_due=ext.due_or_renewal_date,
            cancel_deadline=ext.cancel_deadline,
            source=Commitment.Source.GMAIL,
            status=Commitment.Status.ACTIVE,
            confirmed=False,
            source_message_id=msg_id,
            sender_domain=sender_domain,
            evidence_snippet=extraction.evidence_snippet[:200],
        )
        existing_ids.add(msg_id)
        queued_count += 1

    conn.last_sync = timezone.now()
    conn.save(update_fields=["last_sync", "updated_at"])
    logger.info(
        "gmail_sync_ok user_id=%s scanned=%s queued=%s dupes=%s",
        user.pk,
        len(message_ids),
        queued_count,
        skipped_duplicates,
    )
    return GmailSyncOutcome(
        queued_count=queued_count,
        skipped_duplicates=skipped_duplicates,
        scanned_messages=len(message_ids),
        token_expired=False,
        status_message=(
            f"Scanned {len(message_ids)} recent messages: added {queued_count} item(s) "
            "to your Check-these queue."
        ),
    )


def _revoke_token_at_google(refresh_token: str) -> bool:
    if not refresh_token:
        return False
    body = urllib.parse.urlencode({"token": refresh_token}).encode("utf-8")
    req = urllib.request.Request(
        GOOGLE_REVOKE_URI,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:  # noqa: S310 - HTTPS hardcoded constant
            return int(getattr(resp, "status", 200)) == 200
    except Exception as exc:  # noqa: BLE001 - best-effort remote revoke before local delete
        logger.info("gmail_revoke_remote_note err=%s", type(exc).__name__)
        return False


@transaction.atomic
def disconnect_user_gmail(user: AbstractBaseUser) -> bool:
    """Revoke stored Gmail token (best effort) and wipe encrypted credentials."""
    conn = get_connection_for_user(user)
    if conn is None:
        return False

    revoked_remote = False
    if conn.encrypted_refresh_token:
        try:
            raw_token = decrypt_refresh_token(conn.encrypted_refresh_token)
            revoked_remote = _revoke_token_at_google(raw_token)
        except TokenCryptoError:
            pass

    conn.encrypted_refresh_token = b""
    conn.scope = ""
    conn.status = GmailConnection.Status.REVOKED
    conn.save(update_fields=["encrypted_refresh_token", "scope", "status", "updated_at"])
    return revoked_remote


@transaction.atomic
def delete_all_gmail_data(user: AbstractBaseUser) -> int:
    """Revoke Gmail access and delete all GmailConnection and Gmail-sourced items for ``user``."""
    disconnect_user_gmail(user)
    GmailConnection.objects.filter(user=user).delete()
    deleted_count, _ = Commitment.objects.filter(
        user=user,
        source=Commitment.Source.GMAIL,
    ).delete()
    return int(deleted_count)
