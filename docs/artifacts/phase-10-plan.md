# Phase 10 Implementation Plan — Deployment and Pilot

## Goal
Prepare **UnRegret** for free-tier cloud deployment and a small, safe 18+ pilot (`MASTER_PROMPT.md` Phase 10), without assuming or hardcoding any unconfirmed hosting provider, secrets, or live domain.

## Scope & Deliverables

1. **Production Deployment Configuration (`Procfile`, `.python-version`, `.env.example`, `config/`, `notifications/`):**
   - Add `Procfile` defining `release: python manage.py migrate --noinput && python manage.py collectstatic --noinput` and `web: gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60`.
   - Add `.python-version` (`3.12`) for PaaS runtime matching (`Render` / `PythonAnywhere` / `Fly.io`).
   - Document production environment variables in `.env.example`: `CSRF_TRUSTED_ORIGINS`, `SECURE_SSL_REDIRECT`, and optional `SCHEDULER_TOKEN`.
   - Add `SCHEDULER_TOKEN` setting in `config/settings/base.py` (default `""`) and an optional token-protected `POST /notifications/cron/` endpoint in `notifications/`:
     - Returns `404` whenever `SCHEDULER_TOKEN` is blank/unset (fail-closed off by default).
     - Enforces constant-time comparison (`secrets.compare_digest`) against `X-Scheduler-Token` header or `Authorization: Bearer <token>`, returning `403` JSON on invalid credentials.
     - Enforces per-IP rate limiting (`10/min` -> `429`) via `config/ratelimit.py`.
     - Executes `notifications.services.run_scheduled_jobs()` and returns aggregate non-PII counts JSON (`200`).

2. **Deployment & Pilot Documentation (`docs/DEPLOY.md`, `docs/PILOT_CHECKLIST.md`, `README.md`):**
   - `docs/DEPLOY.md`: step-by-step free deployment guides (Render, PythonAnywhere, Fly.io), environment variables reference, Postgres `DATABASE_URL`, WhiteNoise `CompressedManifestStaticFilesStorage`, Gunicorn startup, 15-minute `run_scheduled_jobs` / `/notifications/cron/` options, Brevo SMTP delivery, and live HTTPS Google OAuth redirect URIs for Sign-In (`allauth`) and Gmail read-only (`/gmail/callback/`).
   - `docs/PILOT_CHECKLIST.md`: pilot onboarding & consent (18+ confirmation, clear privacy disclosure, Limited Use notes), tester setup (Google OAuth Testing mode 100-user / 7-day token limit vs manual-input fallback testers), and pilot metrics to track (`MASTER_PROMPT.md` alignment: check-in completion rate, unwanted subscription actions, regret trend, alert responsiveness).
   - `README.md`: link `docs/DEPLOY.md`, `docs/PILOT_CHECKLIST.md`, `docs/SCHEDULER.md`, and `seed_demo`.

3. **Automated Tests & Production Verification (`tests/test_deploy_pilot.py`):**
   - Verify `manage.py collectstatic --noinput` succeeds cleanly under `config.settings.prod` (`CompressedManifestStaticFilesStorage`, writing into `tmp_path` `STATIC_ROOT`).
   - Verify `config.wsgi.application` loads cleanly with `prod` settings.
   - Verify `POST /notifications/cron/` behavior across unset (`404`), invalid (`403`), valid `X-Scheduler-Token` & `Bearer` (`200`, aggregate counts, zero PII, idempotency), `GET` rejection (`405`), and rate limit (`429`).
   - Verify presence and non-empty essentials of `Procfile`, `.python-version`, `docs/DEPLOY.md`, and `docs/PILOT_CHECKLIST.md`.
   - Confirm full test suite passes with `AI_ENABLED=false` and `GMAIL_ENABLED=false`, plus `ruff check .`, `ruff format --check .`, `manage.py check`, `makemigrations --check --dry-run`, `manage.py check --deploy --settings=config.settings.prod`, `pip-audit`, and Chrome responsive QA (`360px`, `768px`, `1280px`).

4. **Gate 10 (`NEED FROM YOU`):**
   - Write `docs/artifacts/phase-10-walkthrough.md`, update `docs/PROGRESS.md` and `docs/DECISIONS.md` (`ADR-021`), stop at Gate 10, and output a `NEED FROM YOU` block asking the user which free host (`Render`, `PythonAnywhere`, `Fly.io`, etc.) and live domain they choose before merging into `main` and tagging `v1.0`.
