# Phase 9 Implementation Plan: Hardening, Privacy, Polish & End-to-End Verification

**Branch:** `phase/9-hardening`
**Source of Truth:** `docs/MASTER_PROMPT.md` (Sections 0, 3, 5, 6, 7 Phase 9, 8, 9) & `AGENTS.md`

## Objective
Harden UnRegret for real-world deployment and review: enforce strict Django 6.1 CSP (`script-src 'self'`, zero inline JS) and production HTTPS/cookie/CORS/CSRF headers, rate-limit auth and AI HTTP endpoints, publish a plain-language Privacy & Limited Use page plus full JSON data export, add friendly `404`/`500`/`403` error pages, implement `python manage.py seed_demo`, audit query performance and dependencies, and verify full cross-user isolation alongside a complete end-to-end user journey test.

## Planned Changes

### 1. Security Headers, CSP & Production Defaults (`config/`)
- Enable `django.middleware.csp.ContentSecurityPolicyMiddleware` in `config/settings/base.py` with `SECURE_CSP` (`script-src` strictly `CSP.SELF`, `font-src` `CSP.SELF`, `object-src` `CSP.NONE`, `frame-ancestors` `CSP.NONE`, `form-action` `CSP.SELF` + `https://accounts.google.com`).
- Add `<meta name="htmx-config" content='{"allowEval":false}'>` in `templates/base.html`.
- Enforce `SECURE_REFERRER_POLICY`, `SESSION_COOKIE_HTTPONLY`, `SameSite="Lax"` cookies in `base.py`, and add `CSRF_TRUSTED_ORIGINS` + `SESSION_COOKIE_AGE` in `config/settings/prod.py`.
- Verify `python manage.py check --deploy --settings=config.settings.prod` cleanly.

### 2. Auth & AI HTTP Rate Limiting (`config/ratelimit.py` & `config/middleware.py`)
- Add `RateLimitMiddleware` / helpers protecting auth POST routes (`/accounts/login/`, `/accounts/dev-login/`, `/accounts/google/login/`, `/settings/delete-data/`) by client IP (`AUTH_RATE_LIMIT_RPM`, default `20`) and AI HTTP POST routes (`/check/paste/`, `/memory/summarize/`, `/ledger/*/note-reply/`) per authenticated user (`AI_HTTP_RPM_LIMIT`, default `15`), returning a calm HTML/text `429 Too Many Requests` response with `Retry-After`.
- Isolate Django cache cleanly between tests in `tests/conftest.py`.

### 3. Plain-Language Privacy Page & Full Data Export (`accounts/`)
- `GET /privacy/` (`accounts:privacy`) explaining stored records, Gmail Limited Use (`gmail.readonly`, encrypted Fernet tokens, 200-char redacted snippet, no ads/AI training/humans, Disconnect + Delete all), Groq PII redaction + `AI_ENABLED=false` compatibility, and user controls; linked in footer, sign-in, Settings, and Gmail connect pages.
- `GET /settings/export.json` (`accounts:export_data`, `@login_required`) exporting strictly `request.user`'s JSON records (profile, preferences, commitments, usage events, reviews, memory notes, AI notes, prompt logs, notifications, and sanitized Gmail connection status without encrypted token bytes).

### 4. Friendly Error Pages, Demo Seed & Performance Cleanup
- Add `templates/404.html`, `templates/403.html`, and self-contained `templates/500.html` matching our flat palette.
- Remove duplicate `summarize_user_dashboard` call in `ledger/views.py` (`commitment_checkin_view`) and verify bounded SQL queries on Dashboard and Ledger views.
- Create idempotent `python manage.py seed_demo` (`--email`, `--reset`) populating a complete offline demo experience (`Worth it`, `Okay`, `Regret`, regret window, `"Check these"` draft, memory notes, and sample notifications).
- Extend `.github/workflows/ci.yml` to run `pip-audit` cleanly.

### 5. Security, Cross-User Isolation, Secret Scan & E2E Journey Tests
- `tests/test_security_hardening.py`: tests strict CSP headers, zero inline `<script>` / `on*=` attributes across all templates, secret scan hygiene, deploy check, `dev-login` disabled in prod, auth/AI `429` throttling, cross-user isolation (`404`/zero leak) across every user-owned endpoint, sanitized JSON export, error templates, `seed_demo`, and query-count scaling.
- `tests/test_e2e_journey.py`: exercises the full primary journey from sign-in -> onboarding -> ledger commitment + promise -> check-in -> paste & confirm receipt -> scheduled jobs -> notification mark-read -> worth rating & allocation -> monthly report review + CSV -> JSON export -> full account deletion (`DELETE`).
- Run `pre-commit run --all-files`, `ruff`, `manage.py check`, `pytest`, `pip-audit`, and Chrome visual QA at `360px`, `768px`, and `1280px` (`/` seeded demo, `/privacy/`, `404` error page).
