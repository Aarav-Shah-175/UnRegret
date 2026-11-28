# Phase 6 Walkthrough: Feature-Flagged Read-Only Gmail Connection

**Branch:** `phase/6-gmail-sync`
**Plan:** [phase-6-plan.md](./phase-6-plan.md)

## What Was Built

### 1. Google Auth & Gmail SDK Packages (`requirements.txt`)
- Checked PyPI release ages against the `>= 2 weeks old` rule (`2026-11-28`) and skipped newer `google-auth==2.63.1`.
- Pinned stable dependencies:
  - `google-api-python-client==2.202.0`
  - `google-auth==2.62.2`
  - `google-auth-oauthlib==1.5.0`
- Verified `pip-audit` passes with zero known vulnerabilities.

### 2. Encrypted Refresh Token Storage (`gmail_sync/crypto.py`)
- Added `encrypt_refresh_token()` and `decrypt_refresh_token()` backed by `cryptography.fernet.Fernet` reading `FERNET_KEY` from Django settings/`.env`.
- Fails closed with `TokenCryptoError` whenever `FERNET_KEY` is missing, malformed, or fails token decryption — never falling back to plaintext storage.

### 3. Incremental OAuth, Read-Only Sync, Revoke & Delete (`gmail_sync/services.py`)
- **`ensure_gmail_allowed_for_user()`:** Enforces both `settings.GMAIL_ENABLED` and `UserProfile.can_connect_gmail` (`age_confirmed=True`), raising `GmailConfigurationError` or `GmailPermissionError` otherwise.
- **`start_gmail_oauth()` & `complete_gmail_oauth()`:**
  - Builds incremental Google OAuth flows via `google_auth_oauthlib.flow.Flow` requesting **only** `GMAIL_READONLY_SCOPE` (`https://www.googleapis.com/auth/gmail.readonly`), keeping `access_type="offline"`, `include_granted_scopes="true"`, `prompt="consent"`, and `login_hint`.
  - Preserves both `state` (checked with `secrets.compare_digest`) and `google-auth-oauthlib==1.5.0` auto-generated PKCE `code_verifier` in the user session across callback.
  - Passes `scopes=None` during callback token exchange (`complete_gmail_oauth`) so `oauthlib` accepts Google's incremental scope union (`openid`, `email`, `profile` + `gmail.readonly`) without raising `Scope has changed`, then explicitly requires `GMAIL_READONLY_SCOPE` inside `creds.granted_scopes`/`creds.scopes`.
  - Validates `FERNET_KEY` upfront before redirecting so tokens are never collected without encryption capability.
- **`sync_user_gmail()`:**
  - Searches the last 90 days via `GMAIL_BILL_QUERY` (`newer_than:90d (subscription OR renewal OR invoice OR receipt OR billing OR membership OR trial OR "auto-debit")`).
  - Extracts only the sender domain (`_extract_sender_domain`) and transient decoded text (`extract_transient_email_text`, preferring `text/plain` with HTML-stripped fallback) in memory, passes it through `ai.gateway.extract_bill()` (rules-first + PII redaction + redacted Groq fallback), discards raw email bodies immediately, and creates unconfirmed drafts (`confirmed=False`, `source=Commitment.Source.GMAIL`, `source_message_id`, max `200`-char redacted `evidence_snippet`) while deduplicating existing `source_message_id` records.
  - Marks expired/revoked grants (`GmailTokenExpiredError`, `RefreshError`, or HTTP `401`/`403`) cleanly as `GmailConnection.Status.EXPIRED` with `"Reconnect Gmail"` guidance without disrupting manual/paste workflows.
- **`disconnect_user_gmail()` & `delete_all_gmail_data()`:**
  - Best-effort remote revoke at `https://oauth2.googleapis.com/revoke`, wipes `encrypted_refresh_token`, and sets status to `REVOKED`.
  - `"Delete everything Gmail-related"` revokes tokens, deletes the user's `GmailConnection` row, and deletes only `source=Commitment.Source.GMAIL` commitments while preserving manual and pasted items untouched.

### 4. Views, URLs & Privacy-First Templates (`gmail_sync/`, `templates/`, `accounts/`, `ai/`)
- Mounted `gmail_sync.urls` in `config/urls.py`:
  - `GET /gmail/connect/` (`gmail_connect_view`)
  - `POST /gmail/start/` (`gmail_start_oauth_view`)
  - `GET /gmail/callback/` (`gmail_callback_view`)
  - `POST /gmail/sync/` (`gmail_sync_view`)
  - `POST /gmail/disconnect/` (`gmail_disconnect_view`)
  - `POST /gmail/delete-data/` (`gmail_delete_data_view`)
- Built `templates/gmail_sync/connect.html` with clear read-only scope boundaries, Google Limited Use disclosures, Google Cloud **Testing** status explanation (`100` test-user limit, `7`-day consent/token expiry, public verification & security assessment notice), expired-grant `"Reconnect Gmail"` CTA, and `<dialog id="delete-gmail-dialog">` confirmation modal.
- Surfaced live Gmail connection status cleanly on `templates/accounts/settings.html` and `templates/ai/queue.html`.

### 5. Automated Tests (`tests/test_gmail_sync.py`)
- `test_fernet_crypto_roundtrip_and_missing_key_rejected`
- `test_gmail_requires_flag_and_adult_confirmation`
- `test_oauth_start_and_callback_encrypt_token_and_enforce_state`
- `test_complete_oauth_accepts_incremental_scopes_and_requires_gmail_readonly`
- `test_gmail_sync_parses_redacted_receipts_discards_body_and_deduplicates`
- `test_expired_gmail_grant_shows_reconnect_and_keeps_app_working`
- `test_disconnect_and_delete_all_gmail_data_preserve_manual_items` (includes cross-user isolation check)

## Verification Results
- `.\venv\Scripts\pre-commit.exe run --all-files`, `.\venv\Scripts\ruff.exe check .`, `.\venv\Scripts\ruff.exe format --check .`, `manage.py check`, `makemigrations --check --dry-run` -> clean.
- `.\venv\Scripts\pytest.exe` -> **72 passed** (default offline fixture keeps `AI_ENABLED=False` and `GMAIL_ENABLED=False`, plus mocked Gmail/OAuth flows when `GMAIL_ENABLED=True`).
- `.\venv\Scripts\pip-audit.exe` -> `No known vulnerabilities found`.
- Browser QA on Chrome across `/gmail/connect/` (`360x800`, `768x900`, `1280x850` + `<dialog id="delete-gmail-dialog">` open/close), `/settings/` (`1280x850`), and `/check/` (`360x800`) -> zero console errors, all requests HTTP `200`, and zero clipping/horizontal overflow.

## Still Open (Phase 7+)
- **User Setup (Optional Live Gmail):** Enable Gmail API + `gmail.readonly` scope in Google Cloud Console, add test users, set `FERNET_KEY` and `GMAIL_ENABLED=true` in `.env` (or keep `GMAIL_ENABLED=false` for manual/paste mode).
- **Phase 7:** Check-in scheduler & in-app calm notifications (`notifications` management command, quiet hours & `"ask me less"`, `next_reminder_at`).
