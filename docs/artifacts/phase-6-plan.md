# Phase 6 Implementation Plan: Feature-Flagged Gmail Connection

**Branch:** `phase/6-gmail-sync`
**Target tag upon approval:** `v0.6`
**Prerequisites:** Gate 5 approved (`v0.5` merged to `main` and tagged).
**Pinned Google Packages (>= 2 weeks old, `pip-audit` clean):**
- `google-api-python-client==2.202.0` (`2026-11-10`)
- `google-auth==2.62.2` (`2026-11-10`)
- `google-auth-oauthlib==1.5.0` (`2026-09-29`)

## Goal
Implement optional, strictly read-only (`gmail.readonly`) Gmail incremental consent after Google/account sign-in (adults `18+` only, gated by `GMAIL_ENABLED`), Fernet refresh token encryption at rest (`FERNET_KEY`), a 90-day keyword/sender sync pipeline that discards full email bodies and feeds redacted items into `"Check these"` (`confirmed=False`), graceful expired-grant `"Reconnect"` handling, and full **Disconnect** + **Delete everything Gmail-related** controls with plain Google Limited Use disclosures.

## Architecture & Scope

### 1. Token Crypto, OAuth Flow & Read-Only Sync (`gmail_sync/`)
- `gmail_sync/crypto.py`:
  - `encrypt_refresh_token(token)` and `decrypt_refresh_token(ciphertext)` using `cryptography.fernet.Fernet` (`settings.FERNET_KEY`). Rejects storing tokens unencrypted if `FERNET_KEY` is missing or invalid.
- `gmail_sync/services.py`:
  - **18+ & Feature Flag Gate:** Checks `settings.GMAIL_ENABLED` and `user.profile.can_connect_gmail` (`age_confirmed=True`).
  - **Incremental Consent OAuth Flow (`google_auth_oauthlib.flow.Flow`):**
    - Scope locked strictly to `["https://www.googleapis.com/auth/gmail.readonly"]`.
    - Stores CSRF `state` per session, requests `access_type="offline"`, `include_granted_scopes="true"`, `prompt="consent"`, `login_hint=user.email`.
    - Callback exchanges auth code and stores Fernet-encrypted `refresh_token` inside `GmailConnection`.
  - **Sync Pipeline (`sync_user_gmail`):**
    - Queries Gmail (`newer_than:90d` + subscription/receipt/invoice/renewal/billing keywords).
    - Parses MIME headers (`From` -> `sender_domain` only, `Subject`) and extracts transient plain-text body (discarded immediately after extraction — **never persisted**).
    - Skips duplicates cleanly via `(user, source_message_id)`.
    - Calls `ai.gateway.extract_bill()` (redacts PII first, runs rules-first, falls back to redacted Groq when enabled).
    - Saves `Commitment(..., source="gmail", confirmed=False, source_message_id=..., sender_domain=..., evidence_snippet<=200)`.
    - Catches `RefreshError` / `401` / missing refresh token cleanly -> sets `GmailConnection.status = "expired"` and surfaces a calm reconnect prompt while keeping manual/paste flows working.
  - **Disconnect & Delete Controls:**
    - `disconnect_user_gmail(user)`: revokes token against Google's OAuth revoke endpoint (`https://oauth2.googleapis.com/revoke`), wipes `encrypted_refresh_token`, sets `status="revoked"`.
    - `delete_all_gmail_data(user)`: revokes token, deletes `GmailConnection` and deletes all `Commitment(user=user, source="gmail")` rows atomically.

### 2. Routes & UI (`gmail_sync/`, `templates/gmail_sync/`, `templates/accounts/settings.html`, `templates/ai/queue.html`)
- Strictly scoped to `@login_required` (`request.user`):
  - `GET /gmail/connect/` (`gmail_sync:connect`) — Plain explanation screen showing Limited Use rules, Testing-status limits (100 test users, 7-day refresh expiry), and POST button to begin consent (`POST /gmail/start/`).
  - `GET /gmail/callback/` (`gmail_sync:callback`) — Verifies `state`, saves encrypted refresh token, redirects cleanly.
  - `POST /gmail/sync/` (`gmail_sync:sync`) — Triggers on-demand sync for connected 18+ users and routes to `/check/`.
  - `POST /gmail/disconnect/` (`gmail_sync:disconnect`) — Revokes and disconnects Gmail.
  - `POST /gmail/delete-data/` (`gmail_sync:delete_data`) — Revokes and erases every Gmail connection and Gmail-sourced item (with `<dialog>` confirmation modal).
- Settings (`/settings/`) & Queue (`/check/`): Display active status (`Connected` / `Reconnect needed` / `Manual-only (<18)` / `Off (GMAIL_ENABLED=false)`), sync trigger, reconnect prompt, and quick link to Gmail privacy/manage screen.

## Verification Plan
1. `tests/test_gmail_sync.py`: Fernet encryption round-trip & missing-key rejection, `GMAIL_ENABLED=false` & under-18 blocking, OAuth start/callback `state` CSRF validation, sync with mocked Gmail API `list`/`get` (MIMEText + base64 HTML fallback), deduplication on re-sync, zero full-body storage + PII redaction (`<= 200` chars), expired token -> `expired` status + friendly UI notice, Disconnect revoke + token wipe, Delete everything Gmail-related erasing Gmail items while preserving manual items, and cross-user isolation.
2. Full lint/format/security (`ruff`, `pre-commit`, `manage.py check`, `makemigrations --check`, `pytest`, `pip-audit`) + Chrome screenshots across `/gmail/connect/`, `/settings/`, and `/check/` at `360px`, `768px`, and `1280px`.
3. Deliver **NEED FROM YOU** console guide (enable Gmail API, add `gmail.readonly` scope, add test users, set `FERNET_KEY` and `GMAIL_ENABLED=true`, and plain explanation of Testing status limits) + **GATE 6**.
