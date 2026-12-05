# UnRegret

A calm, supportive regret and worthiness tracker for subscriptions, bills, and memberships. It compares what you promised yourself against what actually happened, alerts you inside cancel/return windows, and helps you decide what is worth keeping.

> **Disclaimer:** UnRegret provides guidance based on your own numbers and preferences. It does not provide financial, legal, or professional advice.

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
