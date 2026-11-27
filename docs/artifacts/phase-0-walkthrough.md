# Phase 0 Walkthrough: Setup and Rules

**Branch:** `phase/0-setup`
**Plan:** [phase-0-plan.md](./phase-0-plan.md)

## What Was Built
1. **Machine & Environment Verification:**
   - Verified Python `3.12.10` (`py -3.12`) and Git `2.56.1`.
   - Created `venv/` using Python 3.12.10.
   - Installed pinned packages (each released on or before `2026-11-12`, >= 2 weeks old):
     - Runtime (`requirements.txt`): `Django==6.1.3`, `django-environ==0.14.0`, `dj-database-url==3.1.2`, `whitenoise==6.12.0`, `gunicorn==27.0.1`, `psycopg[binary]==3.3.9`, `cryptography==50.0.2`, `pydantic==2.14.3`.
     - Dev/QA (`requirements-dev.txt`): `pytest==9.2.0`, `pytest-django==4.14.0`, `ruff==0.17.5`, `pre-commit==4.7.0`, `pip-audit==2.10.1`.
2. **Git & Hygiene:**
   - Set default branch `main` and committed `.gitignore` (covering `.env`, `db.sqlite3`, `__pycache__/`, `venv/`, `staticfiles/`, `node_modules/`, `*.pem`, and explicit OAuth/Gmail token file patterns without hiding `tokens.css`) before any code commits.
   - Created branch `phase/0-setup` with small Conventional Commits.
3. **Django Project & Pure-Python Engine:**
   - Created `manage.py` and `config/` with split settings: `config/settings/base.py` (`APP_NAME`, `AI_ENABLED`, `GMAIL_ENABLED`, `dj-database-url`, WhiteNoise, Django 6.1 `MAILERS`), `config/settings/dev.py`, and `config/settings/prod.py` (strict required env vars, `DEBUG=False`, HTTPS/cookie hardening).
   - Scaffolded Django apps: `accounts`, `ledger`, `ai` (including `ai/gateway.py` placeholder), `gmail_sync`, `reports`, `notifications` — each with `apps.py`, `models.py`, `services.py`, `views.py`, `urls.py`, `admin.py`, and `migrations/`.
   - Created pure-Python `engine/` package outside `INSTALLED_APPS` with zero Django imports.
   - Added Phase 0 status page (`/`), JSON health check (`/health/`), and flat SVG favicon (`static/img/favicon.svg`, `/favicon.ico`).
4. **Documentation, Rules & CI:**
   - Saved `docs/MASTER_PROMPT.md` verbatim.
   - Wrote `docs/SPEC.md`, `docs/PROGRESS.md`, `docs/DECISIONS.md`, and `README.md`.
   - Wrote `AGENTS.md` and `.agents/rules/unregret.md` (`trigger: always_on`) covering workflow, design system, AI guardrails, and security invariants.
   - Configured `pyproject.toml` (`ruff` + `pytest`), `.pre-commit-config.yaml`, and `.github/workflows/ci.yml` (runs Ruff lint/format, `manage.py check`, and `pytest` with `AI_ENABLED=false` and `GMAIL_ENABLED=false`).

## How to Run It
```powershell
.\venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python manage.py migrate
python manage.py runserver
```
Then visit `http://127.0.0.1:8000/` or `http://127.0.0.1:8000/health/`.

## How to Test It
All checks ran after the final code edit and passed with zero warnings:
- `.\venv\Scripts\ruff.exe check .` -> `All checks passed!`
- `.\venv\Scripts\ruff.exe format --check .` -> `66 files already formatted`
- `.\venv\Scripts\python.exe manage.py check` -> `System check identified no issues (0 silenced).`
- `.\venv\Scripts\pytest.exe` -> `8 passed` (`tests/test_smoke.py` and `tests/test_engine_boundary.py`, with `AI_ENABLED=false` and `GMAIL_ENABLED=false`).
- `.\venv\Scripts\pip-audit.exe` -> `No known vulnerabilities found`.
- Browser verification in Chrome at `360px`, `768px`, and `1280px` widths on `http://127.0.0.1:8000/` and `/health/`: clean layout without horizontal overflow, flat cream/teal palette, square button/badge corners, and zero console/network errors after adding `favicon.svg`.

## What Remains Open
- **Gate 0 approval:** Awaiting user review to merge `phase/0-setup` into `main` and tag `v0.0`.
- **GitHub push (optional):** Confirm remote repository creation/push commands with the user.
- **Phase 1–10 features:** Design system + clickable fake-data skin (Phase 1), database models & auth (Phase 2), pure-Python engine & ledger (Phase 3), and subsequent phases.
