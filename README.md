# UnRegret

A calm, supportive regret and worthiness tracker for subscriptions, bills, and memberships. It compares what you promised yourself against what actually happened, alerts you inside cancel/return windows, and helps you decide what is worth keeping.

> **Disclaimer:** UnRegret provides guidance based on your own numbers and preferences. It does not provide financial, legal, or professional advice.

- **Live App:** https://unregret.onrender.com *(Render Free Web Service + Supabase PostgreSQL)*

## Tech Stack
- **Backend:** Python 3.12 (`3.12.10`), Django 6.1.3, Gunicorn (`config.wsgi:application`)
- **Frontend:** Server-rendered Django templates, vendored HTMX + Chart.js (zero CDNs), self-hosted DM Sans fonts, and flat light/dark CSS
- **Database & Cache:** SQLite locally; external PostgreSQL in production (`dj-database-url` + `psycopg3` with `sslmode=require`) + PostgreSQL `DatabaseCache` (`unregret_cache`)
- **Authentication:** Google Sign-In only in production (`django-allauth` with `SOCIALACCOUNT_ONLY=True`), optional env-gated passcode demo workspace (`DEMO_LOGIN_ENABLED`), and `DEBUG`-only local dev sign-in
- **Integrations (Optional):** Groq LLM gateway (`ai/gateway.py`), read-only Gmail sync (`gmail.readonly` encrypted with `FERNET_KEY`), and Brevo HTTPS transactional email (`notifications/email_backends.py`)

## Architecture Overview
- **Request Flow:** Client requests hit Render's HTTPS edge -> `SecurityMiddleware` -> `ContentSecurityPolicyMiddleware` (strict `script-src 'self'`) -> `WhiteNoiseMiddleware` (pre-compressed fingerprinted static assets) -> `RateLimitMiddleware` (proxy-aware auth/AI/form throttling) -> Django views/services -> PostgreSQL.
- **Pure-Python Rules Engine (`engine/`):** Deterministic day-paced utilization, projected cost-per-use, worth scores, budget alignment, and renewal actions (`Renew`, `Raise budget`, `Downgrade`, `Pause`, `Cancel`) live cleanly in `engine/` with zero Django imports.
- **Domain Apps:** `accounts/` (profiles, onboarding, export/deletion, gated demo auth), `ledger/` (commitments, goals, HTMX check-ins, budget split), `reports/` (monthly aggregations, Chart.js payloads, CSV export), `notifications/` (quiet-hours cadence, inbox, token-gated `/notifications/cron/`), `ai/` (PII-redacted extraction, schema validation, number checker), and `gmail_sync/` (`gmail.readonly` OAuth).

## Requirements
- Python 3.12+
- Git

## Local Setup (Windows PowerShell)

```powershell
# 1. Create and activate the virtual environment (Python 3.12+)
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Install pinned dependencies (including dev/test tools)
pip install -r requirements-dev.txt

# 3. Copy the example environment file
Copy-Item .env.example .env

# 4. Run database migrations, optionally seed demo data, and start the server
python manage.py migrate
python manage.py seed_demo  # optional offline demo account (demo@unregret.local)
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser or check `http://127.0.0.1:8000/health/`.

## Environment Variables (Names Only — See `.env.example`)
- **Core / Security:** `APP_NAME`, `APP_OPERATOR_NAME`, `SUPPORT_EMAIL`, `LEGAL_EFFECTIVE_DATE`, `DJANGO_SETTINGS_MODULE`, `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SECURE_SSL_REDIRECT`, `TRUST_PROXY_IP_HEADERS`, `PYTHON_VERSION`
- **Database & Static:** `DATABASE_URL`, `DATABASE_SSL_REQUIRE`, `DB_CONN_MAX_AGE`, `WHITENOISE_MAX_AGE`
- **Authentication & Demo:** `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `DEMO_LOGIN_ENABLED`, `DEMO_LOGIN_EMAIL`, `DEMO_LOGIN_PASSWORD`
- **Optional AI & Gmail:** `AI_ENABLED`, `GROQ_API_KEY`, `GROQ_MODEL_FAST`, `GROQ_MODEL_QUALITY`, `GMAIL_ENABLED`, `FERNET_KEY`
- **Email & Cron:** `EMAIL_BACKEND`, `BREVO_API_KEY`, `BREVO_API_URL`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, `SCHEDULER_TOKEN`

## Scheduler, Deployment & Pilot Docs
- **Deployment Guide:** [`docs/DEPLOY.md`](docs/DEPLOY.md) (Render, PythonAnywhere, Fly.io, Postgres, WhiteNoise, Brevo SMTP, live Google OAuth URIs, and optional `POST /notifications/cron/`).
- **Scheduler Guide:** [`docs/SCHEDULER.md`](docs/SCHEDULER.md) (`python manage.py run_scheduled_jobs` every 15 minutes).
- **18+ Pilot Checklist:** [`docs/PILOT_CHECKLIST.md`](docs/PILOT_CHECKLIST.md) (consent, Google Testing-mode limits, and pilot metrics).

## Quality Checks

```powershell
# Run tests
pytest

# Lint & check formatting
ruff check .
ruff format --check .

# Check Django configuration
python manage.py check

# Audit installed packages for known vulnerabilities
pip-audit
```

## Project Layout
- `config/`: Django project configuration and split settings (`base.py`, `dev.py`, `prod.py`).
- `accounts/`: User profiles, onboarding, preferences, and data controls.
- `ledger/`: Commitments, promise plans, usage events, and review queue.
- `engine/`: Pure-Python rules and worthiness calculations (no Django imports).
- `ai/`: Groq gateway, redaction, Pydantic schemas, fallbacks, and memory.
- `gmail_sync/`: Optional read-only Gmail receipt sync (`GMAIL_ENABLED`).
- `reports/`: Monthly reports, Chart.js datasets, print view, and CSV export.
- `notifications/`: Question etiquette, alerts, and `run_scheduled_jobs`.
- `docs/`: Source specification, progress log, architectural decisions, and phase artifacts.
