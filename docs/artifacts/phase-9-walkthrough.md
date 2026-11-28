# Phase 9 Walkthrough: Hardening, Privacy, Polish & End-to-End Verification

**Branch:** `phase/9-hardening`
**Plan:** [phase-9-plan.md](./phase-9-plan.md)

## What Was Built

### 1. Security Headers, Strict CSP & Production Config (`config/`)
- Enabled Django 6.1 `django.middleware.csp.ContentSecurityPolicyMiddleware` and `SECURE_CSP` in `config/settings/base.py`:
  - `script-src 'self'` (zero `'unsafe-inline'`, zero `'unsafe-eval'`), `font-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`, `base-uri 'self'`, and `form-action 'self' https://accounts.google.com` (for Google Sign-In and Gmail incremental OAuth redirects).
  - Enforced `SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"`, `SECURE_CONTENT_TYPE_NOSNIFF = True`, `X_FRAME_OPTIONS = "DENY"`, `SESSION_COOKIE_HTTPONLY = True`, and `SameSite = "Lax"` cookies.
- Added `<meta name="htmx-config" content='{"allowEval":false}'>` in `templates/base.html` and verified zero inline `<script>` tags or `on*=` attributes across all HTML templates.
- Added `CSRF_TRUSTED_ORIGINS` and `SESSION_COOKIE_AGE` to `config/settings/prod.py`; verified `manage.py check --deploy --settings=config.settings.prod` cleanly (`System check identified no issues`).

### 2. Auth & AI HTTP Endpoint Rate Limiting (`config/ratelimit.py`)
- Implemented `RateLimitMiddleware` using direct `REMOTE_ADDR` client identity (without trusting spoofable forwarding headers) backed by Django cache:
  - **Auth POST routes** (`/accounts/login/`, `/accounts/dev-login/`, `/accounts/google/login/`, `/settings/delete-data/`, `/gmail/start/`): capped at `AUTH_RATE_LIMIT_RPM` (default `20/min`).
  - **AI HTTP POST routes** (`/check/paste/`, `/memory/summarize/`, `/ledger/<pk>/note-reply/`): capped at `AI_HTTP_RPM_LIMIT` (default `15/min`) per user.
  - Returns `templates/429.html` (`429 Too Many Requests`) with `Retry-After`.
- Updated `tests/conftest.py` to clear Django cache across isolated tests.

### 3. Plain-Language Privacy Page, JSON Data Export & Friendly Error Pages (`accounts/`, `templates/`)
- Added public `GET /privacy/` (`accounts:privacy`, linked in footer, `/accounts/login/`, `/settings/`, and `/gmail/connect/`) explaining stored records, Google Limited Use compliance (`gmail.readonly`, encrypted Fernet tokens, 200-char snippet cap, zero ad/training/human access), Groq PII redaction + offline mode, and user controls.
- Added `GET /settings/export.json` (`accounts:export_data`, `export_user_data_payload()`) downloading user-scoped JSON while omitting `encrypted_refresh_token` and secrets.
- Added warm, flat-styled `templates/404.html`, `templates/403.html`, `templates/429.html`, and self-contained `templates/500.html`.

### 4. Performance Fix, CI Audit & Offline Demo Seeding
- Removed duplicate `summarize_user_dashboard` execution in `ledger/views.py` (`commitment_checkin_view`) and asserted bounded SQL query counts (`<= 22` queries on `/` Dashboard).
- Created idempotent `python manage.py seed_demo` (`--email`, `--reset`) populating an offline demo workspace with 4 confirmed items, 1 `"Check these"` draft, memory notes, and sample notifications.
- Updated `.github/workflows/ci.yml` to run `pip-audit`.

### 5. Security, Cross-User Isolation & E2E Tests
- **`tests/test_security_hardening.py`:** Tests strict CSP & headers, zero inline `<script>` / `on*=` attributes, `dev-login` 404 when `DEBUG=False`, deploy check cleanliness, `429` rate limits, cross-user `404` / zero-leak isolation across every app/resource, sanitized JSON export, error templates, `.gitignore`/git secret hygiene, `seed_demo` idempotency, and bounded Dashboard query count.
- **`tests/test_e2e_journey.py`:** Exercises the full primary user journey end-to-end (sign-in -> onboarding -> commitment + promise -> HTMX check-in -> paste & confirm receipt -> scheduled jobs -> notification read -> worth rating & allocation -> month-end review & CSV -> JSON export -> full account `DELETE`).

## Verification Results
- `.\venv\Scripts\pre-commit.exe run --all-files`, `.\venv\Scripts\ruff.exe check .`, `.\venv\Scripts\ruff.exe format --check .`, `manage.py check`, `makemigrations --check --dry-run` -> clean (`127 files`).
- `manage.py check --deploy --settings=config.settings.prod` -> `System check identified no issues (0 silenced)`.
- `.\venv\Scripts\pytest.exe` -> **90 passed** in `9.93s` (`AI_ENABLED=False` and `GMAIL_ENABLED=False` default fixtures).
- `.\venv\Scripts\pip-audit.exe` -> `No known vulnerabilities found`.
- Browser QA on Chrome across `/privacy/` (`360x800`, `1280x850`), `/` Dashboard (`1280x850` + live HTMX `Yes (+1)`), `/ledger/` (`360x800`), `/reports/` (`768x900` Chart.js), and `/settings/` (`1280x850`) -> HTTP `200` on all assets, **0 CSP violations, 0 HTMX/Chart.js/JS console errors**.

## Still Open (Phase 10)
- **Phase 10 (Deployment & Pilot):** Help user choose a free host (`NEED FROM YOU`), write `docs/DEPLOY.md` and `docs/PILOT_CHECKLIST.md`, configure live production env/database/static/15-min cron/OAuth redirect URIs, and tag `v1.0`.
