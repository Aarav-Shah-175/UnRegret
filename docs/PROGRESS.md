# UnRegret Progress

## Current Status
- **Active Phase:** Phase 10 complete (`v1.0`) — Ready for Render Free + Supabase Postgres + Brevo API live pilot deployment
- **Active Branch:** `main`
- **Latest Tag:** `v1.0` (pushed `main`, `v0.0`–`v1.0` to `origin`)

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
- [x] **Phase 6 (`v0.6`):**
  - Wrote [phase-6-plan.md](./artifacts/phase-6-plan.md), audited package release ages (>= 2 weeks old), and pinned `google-api-python-client==2.202.0`, `google-auth==2.62.2`, and `google-auth-oauthlib==1.5.0` (`pip-audit` clean).
  - Implemented `gmail_sync/crypto.py` (strict `FERNET_KEY` Fernet encryption for stored refresh tokens) and `gmail_sync/services.py` (incremental `gmail.readonly` OAuth with PKCE `code_verifier` session binding, `scopes=None` callback support for incremental `openid`/`email`/`profile` union + strict `gmail.readonly` check, `18+` and `GMAIL_ENABLED` gates, last-90-day sync with immediate raw-body discard + redacted `<=200`-char snippets, expired-token handling, best-effort remote revoke, and full `"Delete everything Gmail-related"`).
  - Built `/gmail/connect/`, Settings Gmail card, Check-these Gmail sync banner, Google Limited Use + Testing-status disclosures, and `<dialog id="delete-gmail-dialog">`.
  - Added 7 integration/crypto/sync tests (`tests/test_gmail_sync.py`), ran full Chrome responsive QA (`360px`, `768px`, `1280px`), and wrote [phase-6-walkthrough.md](./artifacts/phase-6-walkthrough.md).
- [x] **Phase 7 (`v0.7`):**
  - Wrote [phase-7-plan.md](./artifacts/phase-7-plan.md) and documented local/hosted 15-minute scheduling in [SCHEDULER.md](./SCHEDULER.md).
  - Added `UserProfile.email_reminders_enabled` & `next_reminder_at` (`accounts/migrations/0002_...`), Settings email reminder toggle, `notifications/cadence.py` (pure intervals & overnight quiet hours), `notifications/etiquette.py` (daily caps, skip cooldowns, no consecutive repeat, `ask_less`), and `"Skip for now"` check-in support.
  - Built idempotent `python manage.py run_scheduled_jobs` (`checkins`, `regret_window`, `renewal`, optional `gmail_sync`, `memory` summarization, and quiet-hours-safe Django 6.1 `MAILERS` digest email supporting `console` offline and Brevo SMTP via `.env`).
  - Built `/notifications/` inbox + HTMX live `Mark read` OOB badge/header counter sync, `UNREAD_NOTIFICATIONS_COUNT`, 7 test suites (`tests/test_notifications.py`), Chrome QA (`360px`, `768px`, `1280px`), and [phase-7-walkthrough.md](./artifacts/phase-7-walkthrough.md).
- [x] **Phase 8 (`v0.8`):**
  - Wrote [phase-8-plan.md](./artifacts/phase-8-plan.md), built calendar-month report aggregation, `MonthlyReview` persistence, formula-safe CSV export (`render_monthly_report_csv`), and buddy month-end summary (`ai.gateway.phrase_note()`).
  - Implemented `/reports/` & `/reports/export.csv` (`reports/views.py`, `reports/urls.py`), wired signed-in **Report** navigation cleanly, made `static/js/charts.js` currency labels dynamic, and hooked month-end `MONTHLY_REPORT` alerts into `run_scheduled_jobs`.
  - Added 4 test suites (`tests/test_reports.py`), ran full Chrome responsive QA (`360px`, `768px`, `1280px`) verifying Chart.js rendering + live stepper save, and wrote [phase-8-walkthrough.md](./artifacts/phase-8-walkthrough.md).
- [x] **Phase 9 (`v0.9`):**
  - Wrote [phase-9-plan.md](./artifacts/phase-9-plan.md) and enabled strict Django 6.1 CSP (`script-src 'self'`, `htmx-config allowEval:false`), `X-Frame-Options: DENY`, `Referrer-Policy`, and production `CSRF_TRUSTED_ORIGINS` (`check --deploy` clean).
  - Implemented `config/ratelimit.py` (`RateLimitMiddleware` `429` throttling on auth & AI endpoints), public `/privacy/` disclosure page, sanitized `/settings/export.json` download, `404`/`403`/`429`/`500` error templates, `python manage.py seed_demo`, CI `pip-audit`, and Dashboard HTMX query dedupe.
  - Added [test_security_hardening.py](../../tests/test_security_hardening.py) and [test_e2e_journey.py](../../tests/test_e2e_journey.py) (`90 passed` total), verified strict CSP & seeded views in Chrome (`360px`, `768px`, `1280px`), and wrote [phase-9-walkthrough.md](./artifacts/phase-9-walkthrough.md).
- [x] **Phase 10 (`v1.0`):**
  - Wrote [phase-10-plan.md](./artifacts/phase-10-plan.md), added executable `build.sh`, `.gitattributes` (LF enforcement), `Procfile`, and `.python-version` (`3.12.10`), documented Render + Neon/Supabase + Brevo API variables in `.env.example`, and removed the orphaned `chart.umd.min.js.map` sourcemap footer so WhiteNoise `CompressedManifestStaticFilesStorage` compiles cleanly under `config.settings.prod`.
  - Added `notifications/email_backends.BrevoApiEmailBackend` (`POST https://api.brevo.com/v3/smtp/email` via `BREVO_API_KEY` for Render Free SMTP port blocks), automatic Postgres SSL (`DATABASE_SSL_REQUIRE` without affecting SQLite), `*.onrender.com` / `RENDER_EXTERNAL_HOSTNAME` host + CSRF support in `config/settings/prod.py`, and optional fail-closed `POST /notifications/cron/` (`SCHEDULER_TOKEN`).
  - Wrote [DEPLOY.md](./DEPLOY.md) (Render Free `./build.sh` + Neon/Supabase Postgres + Brevo HTTP API + PythonAnywhere + Fly.io) and [PILOT_CHECKLIST.md](./PILOT_CHECKLIST.md) (18+ consent, Google Testing-mode limits, metrics), updated [README.md](../../README.md), added tests in [test_deploy_pilot.py](../../tests/test_deploy_pilot.py) and [test_notifications.py](../../tests/test_notifications.py), anchored month-end test timestamps in [test_reports.py](../../tests/test_reports.py), ran Chrome QA (`360px`, `768px`, `1280px`), and wrote [phase-10-walkthrough.md](./artifacts/phase-10-walkthrough.md).
- [x] **Production Readiness Hardening (`main`):**
  - Enforced `SOCIALACCOUNT_ONLY=True` (disabling Allauth signup/reset routes), Render proxy IP-aware atomic rate limiting + form throttling, PostgreSQL `DatabaseCache` (`unregret_cache`), JSON `500` handling for `/notifications/cron/`, `400.html` + visible HTMX error alerts, `render.yaml` Blueprint (`--workers 1 --threads 4`, `/health/` DB probe + `SECURE_REDIRECT_EXEMPT`), `WHITENOISE_MAX_AGE=86400`, notification `(user, read_at)` index + list pagination, SEO/OG metadata, env-gated demo login (`DEMO_LOGIN_ENABLED` + `DEMO_LOGIN_PASSWORD`), and comprehensive docs in [README.md](../../README.md).

## Next Up
- Push final production-ready updates to `main`, verify Render Free Blueprint/env vars + Supabase Session Pooler on `https://unregret.onrender.com`, and run the pre-demo checklist.
