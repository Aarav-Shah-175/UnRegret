# UnRegret Progress

## Current Status
- **Active Phase:** Phase 6 — Feature-flagged read-only Gmail connection (awaiting Gate 6 review & optional live Gmail API / Fernet setup)
- **Active Branch:** `phase/6-gmail-sync`
- **Latest Tag:** `v0.5` (pushed `main`, `v0.0`–`v0.5` to `origin`; live Groq `openai/gpt-oss-20b` & `openai/gpt-oss-120b` verified)

## Completed
- [x] **Phase 0 (`v0.0`):** Repo setup, `.gitignore`, Python 3.12 `venv/`, split settings, app skeletons, pure-Python `engine/`, `SPEC.md`, `AGENTS.md`, Antigravity rules, CI, and baseline checks.
- [x] **Phase 1 (`v0.1`):** Flat design system (`tokens.css`, `app.css`), self-hosted `DM Sans` / `HTMX` / `Chart.js` / `Lucide` icons, and all 8 clickable sample-data screens verified at `360px`, `768px`, and `1280px`.
- [x] **Phase 2 (`v0.2`):** Full data schema (`SCHEMA.md`), Google Sign-In (`openid`, `email`, `profile`), `DEBUG`-only dev login, 4-step onboarding, Settings (`₹1,23,456` formatting), and delete-my-data flow.
- [x] **Phase 3 (`v0.3`):** Pure-Python `engine/rules.py` (utilization, cost per use, min-3 optimism multiplier, `30/14/7/1` regret windows, role thresholds), Regret Ledger CRUD, post-creation monthly promise prompt, one-tap HTMX OOB check-ins, `<dialog>` closing modal, and 30-day upcoming timeline.
- [x] **Phase 4 (`v0.4`):** Pure-Python `engine/worth.py` (worth score `w`, category-neutral budget allocation, `Renew / Downgrade / Pause / Cancel` recommendations, template buddy notes), live Budget Allocation sliders (`/ledger/allocation/`), Worth Score + rating chips, and Ledger `Worth it` / `Regret` filters.
- [x] **Phase 5 (`v0.5`):**
  - Wrote [phase-5-plan.md](./artifacts/phase-5-plan.md) and pinned `groq==1.7.0` (`pip-audit` clean).
  - Built PII redaction (`ai/redaction.py`), numeric fact verifier (`ai/number_checker.py`), Pydantic schemas + strict JSON schema helper (`ai/schemas.py`), rules-first parser (`ai/rules_parser.py`), cache rate-limiter/token budgets (`ai/rate_limit.py`), per-user token-budgeted memory & summarization (`ai/memory.py`), and single SDK boundary `ai/gateway.py` (`tests/test_ai_boundary.py`).
  - Built 55-sample golden evaluation dataset (`tests/golden/receipts.json`) + `ai/eval.py` (`100.0%` field accuracy, `0` PII leaks, `0` injection breaches).
  - Built `"Check these"` & `"Paste a receipt"` queue (`/check/`), `"What I remember about you"` memory editor (`/memory/`), and wired detail buddy questions through the gateway.
  - Verified `65 passed` in `pytest` (including cross-user `404` isolation and mocked Groq retries/number-checks), `ruff`, `pre-commit`, `pip-audit`, and Chrome screenshots at `360px`, `768px`, and `1280px`, and wrote [phase-5-walkthrough.md](./artifacts/phase-5-walkthrough.md).
- [x] **Phase 6:**
  - Wrote [phase-6-plan.md](./artifacts/phase-6-plan.md), audited package release ages (>= 2 weeks old), and pinned `google-api-python-client==2.202.0`, `google-auth==2.62.2`, and `google-auth-oauthlib==1.5.0` (`pip-audit` clean).
  - Implemented `gmail_sync/crypto.py` (strict `FERNET_KEY` Fernet encryption for stored refresh tokens) and `gmail_sync/services.py` (incremental `gmail.readonly` OAuth with PKCE `code_verifier` session binding, `18+` and `GMAIL_ENABLED` gates, last-90-day sync with immediate raw-body discard + redacted `<=200`-char snippets, expired-token handling, best-effort remote revoke, and full `"Delete everything Gmail-related"`).
  - Built `/gmail/connect/`, Settings Gmail card, Check-these Gmail sync banner, Google Limited Use + Testing-status disclosures, and `<dialog id="delete-gmail-dialog">`.
  - Added 7 integration/crypto/sync tests (`tests/test_gmail_sync.py`), ran full Chrome responsive QA (`360px`, `768px`, `1280px`), and wrote [phase-6-walkthrough.md](./artifacts/phase-6-walkthrough.md).

## Next Up
- User optionally sets `FERNET_KEY`, enables the Gmail API + `gmail.readonly` scope + test users in Google Cloud Console, and sets `GMAIL_ENABLED=true` via **NEED FROM YOU** steps (manual & paste modes remain 100% functional without it).
- Merge `phase/6-gmail-sync` into `main`, tag `v0.6`, and push to `origin` once Gate 6 is approved.
- **Phase 7:** Check-in scheduler & calm notifications (`notifications` management command, quiet hours & `"ask me less"`, `next_reminder_at`).
