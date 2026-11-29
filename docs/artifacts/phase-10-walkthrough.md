# Phase 10 Walkthrough — Deployment and Pilot

## What Was Built
1. **Production Deployment Runtime & Manifest Verification:**
   - Added [`Procfile`](../../Procfile) with automatic release `migrate` + `collectstatic --noinput` and Gunicorn WSGI startup (`gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60`).
   - Added [`.python-version`](../../.python-version) (`3.12.10`) matching the verified local runtime.
   - Documented production HTTPS environment variables (`CSRF_TRUSTED_ORIGINS`, `SECURE_SSL_REDIRECT`, `SCHEDULER_TOKEN`) in [`.env.example`](../../.env.example).
   - Fixed a production `collectstatic` blocker uncovered by automated deploy testing: removed the orphaned `//# sourceMappingURL=chart.umd.min.js.map` footer in [`static/vendor/chart.umd.min.js`](../../static/vendor/chart.umd.min.js) so WhiteNoise `CompressedManifestStaticFilesStorage` succeeds cleanly under `config.settings.prod`.

2. **Optional Free-Host Cron Endpoint (`POST /notifications/cron/`):**
   - Added `SCHEDULER_TOKEN` setting in [`config/settings/base.py`](../../config/settings/base.py) (defaults to `""`).
   - Added `notification_cron_view` in [`notifications/views.py`](../../notifications/views.py) and route [`notifications/urls.py`](../../notifications/urls.py):
     - Returns `404` when `SCHEDULER_TOKEN` is blank/unset (fail-closed off by default).
     - Rejects non-POST (`405`), enforces per-IP rate limiting (`10/min` -> `429`), checks `X-Scheduler-Token` or `Authorization: Bearer <token>` with `secrets.compare_digest` (`403` on mismatch), executes `notifications.services.run_scheduled_jobs()`, and returns aggregate non-PII `SchedulerRunReport` counters (`200` JSON).

3. **Deployment & 18+ Pilot Guides (`docs/DEPLOY.md`, `docs/PILOT_CHECKLIST.md`, `README.md`):**
   - Wrote [`docs/DEPLOY.md`](../DEPLOY.md) covering all production env vars, Postgres `DATABASE_URL`, WhiteNoise static files, Gunicorn, Brevo SMTP delivery, live HTTPS Google OAuth callback URLs (`/accounts/google/login/callback/` and `/gmail/callback/`), and free-tier host instructions for **Render**, **PythonAnywhere**, and **Fly.io**.
   - Wrote [`docs/PILOT_CHECKLIST.md`](../PILOT_CHECKLIST.md) covering pre-invite verification, plain-language 18+ tester consent disclosures, Google OAuth Testing-mode limits (`100` listed test users, `7 days` token expiry + manual-mode testers), and behavioral pilot metrics.
   - Updated [`README.md`](../../README.md) with `seed_demo` setup notes and links to `DEPLOY.md`, `SCHEDULER.md`, and `PILOT_CHECKLIST.md`.

4. **Automated Deploy & Pilot Verification (`tests/test_deploy_pilot.py`):**
   - [`tests/test_deploy_pilot.py`](../../tests/test_deploy_pilot.py) verifies deploy artifact contents, `config.wsgi.application` importability and `collectstatic --noinput` under `config.settings.prod` (`staticfiles.json` manifest generated), and full security/execution behavior of `POST /notifications/cron/`.

---

## How to Run & Test Locally
```powershell
# Standard quality & test suite
.\venv\Scripts\pre-commit.exe run --all-files
.\venv\Scripts\ruff.exe check .
.\venv\Scripts\ruff.exe format --check .
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\venv\Scripts\pytest.exe
.\venv\Scripts\pip-audit.exe

# Offline flag check (AI and Gmail disabled)
$env:AI_ENABLED='false'; $env:GMAIL_ENABLED='false'; .\venv\Scripts\pytest.exe

# Production settings & deploy check (with dummy prod test env vars)
$env:SECRET_KEY='replace-with-50plus-char-random-secret-key-0123456789abcd'; $env:ALLOWED_HOSTS='pilot.example.com'; .\venv\Scripts\python.exe manage.py check --deploy --settings=config.settings.prod
```

---

## Verification Observed
- **Lint, formatting & Django checks:** `ruff check .`, `ruff format --check .`, `manage.py check`, `makemigrations --check --dry-run`, `pre-commit run --all-files`, and `manage.py check --deploy --settings=config.settings.prod` clean with `0` issues.
- **Test suites & package audit:** `pytest` passed cleanly (**93 passed**, including `tests/test_deploy_pilot.py` and an explicit run with `AI_ENABLED=false` and `GMAIL_ENABLED=false`); `pip-audit` reported `No known vulnerabilities found`.
- **Responsive Chrome QA (`360px`, `768px`, `1280px`):** Verified `/health/` (`200 OK`), `/privacy/` (`1280x850`), seeded `/` Dashboard (`360x800` bottom tabs, `768x900` left sidebar, `1280x850` desktop), `/notifications/` (`360x800`), and `/reports/` (`1280x850` Chart.js dual charts rendering cleanly without `.map` errors) — zero console errors, zero CSP violations, and zero failed HTTP requests.

---

## What Remains Open (Gate 10)
- Waiting for user host/domain selection (**NEED FROM YOU**: Render vs. PythonAnywhere vs. Fly.io, live domain for HTTPS OAuth redirect URIs, and confirmation of `"continue"`) before merging `phase/10-deploy-pilot` into `main` and tagging `v1.0`.
