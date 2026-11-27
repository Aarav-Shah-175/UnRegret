# Phase 0 Implementation Plan: Setup and Rules

**Branch:** `phase/0-setup`
**Target tag upon approval:** `v0.0`

## Goal
Establish a clean, reproducible, review-driven Django 6.1 project workspace for UnRegret with Python 3.12+, pinned dependencies (each stable and at least two weeks old), split settings (`base`, `dev`, `prod`), empty-but-structured app modules (`accounts`, `ledger`, `ai`, `gmail_sync`, `reports`, `notifications`, plus pure-Python `engine/`), linting/testing/audit tooling, CI workflow, living project documentation, and Antigravity rules.

## Machine & Repo Pre-Checks
- Verify Python 3.12+ (`Python 3.12.10` via `py -3.12`) and Git (`2.56.1`).
- Set initial branch to `main`, create `.gitignore` before the first commit, then branch `phase/0-setup` from `main`.
- Preserve `docs/MASTER_PROMPT.md` verbatim as the single source of truth.

## Planned Architecture & Files

### 1. Environment & Pinned Dependencies
- Virtual environment in `venv/` (Python 3.12.10).
- `requirements.txt` (runtime, pinned versions released <= 2026-11-14):
  - `Django==6.1.3`
  - `django-environ==0.14.0`
  - `dj-database-url==3.1.2`
  - `whitenoise==6.12.0`
  - `gunicorn==27.0.1`
  - `psycopg[binary]==3.3.9`
  - `cryptography==50.0.2`
  - `pydantic==2.14.3`
- `requirements-dev.txt` (includes `-r requirements.txt` plus dev/QA tools <= 2026-11-14):
  - `pytest==9.2.0`
  - `pytest-django==4.14.0`
  - `ruff==0.17.5`
  - `pre-commit==4.7.0`
  - `pip-audit==2.10.1`
  *(Phase 2/5/6 SDKs such as `django-allauth`, `groq`, `google-api-python-client`, `google-auth`, `google-auth-oauthlib` can be introduced in their respective phases or verified now — keeping Phase 0 dependencies focused or clearly documented avoids unused attack surface while still pinning everything cleanly.)*
- Actually let's evaluate: should `requirements.txt` hold only Phase 0 runtime packages or all core stack packages? Installing only what is actively needed or installing the stack now? Wait: `requirements.txt` with `Django`, `django-environ`, `dj-database-url`, `whitenoise`, `gunicorn`, `psycopg[binary]` right now keeps Phase 0 minimal and clean, and each phase adds its new pinned dependencies (after `pip-audit`). Let's document that in `docs/DECISIONS.md`!

### 2. Django Project & App Layout
```text
UnRegret/
├── .agents/rules/unregret.md
├── .github/workflows/ci.yml
├── .gitignore
├── .pre-commit-config.yaml
├── .env.example
├── AGENTS.md
├── README.md
├── manage.py
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
├── config/
│   ├── __init__.py
│   ├── asgi.py
│   ├── urls.py
│   ├── wsgi.py
│   └── settings/
│       ├── __init__.py
│       ├── base.py
│       ├── dev.py
│       └── prod.py
├── accounts/
├── ledger/
├── engine/              # Pure Python only — zero Django imports
├── ai/
├── gmail_sync/
├── reports/
├── notifications/
├── templates/
│   └── home.html        # Minimal Phase 0 status page for server/screenshot check
├── static/
├── tests/
│   ├── test_smoke.py
│   └── test_engine_boundary.py
└── docs/
    ├── MASTER_PROMPT.md
    ├── SPEC.md
    ├── PROGRESS.md
    ├── DECISIONS.md
    └── artifacts/
        ├── phase-0-plan.md
        └── phase-0-walkthrough.md
```

### 3. Split Settings & Feature Flags
- `config/settings/base.py`: `APP_NAME`, `AI_ENABLED`, `GMAIL_ENABLED`, `DATABASE_URL` parsing via `dj-database-url` (fallback SQLite), WhiteNoise middleware + `CompressedManifestStaticFilesStorage`, templates dir, logging config (no PII/content).
- `config/settings/dev.py`: `DEBUG=True` default, dev-only fallback `SECRET_KEY` (only when `SECRET_KEY` env var is absent), `ALLOWED_HOSTS=['localhost', '127.0.0.1']`, console email backend, standard `StaticFilesStorage` so dev/tests don't require `collectstatic`.
- `config/settings/prod.py`: `DEBUG=False`, strict env `SECRET_KEY` & `ALLOWED_HOSTS`, HTTPS/secure cookies/HSTS/XSS/nosniff settings, `CompressedManifestStaticFilesStorage`.
- Minimal endpoints in Phase 0:
  - `GET /` -> simple status template showing `APP_NAME` and Phase 0 readiness (no fake app skin yet; skin comes in Phase 1).
  - `GET /health/` -> JSON healthcheck `{"status": "ok", "app": APP_NAME, "ai_enabled": ..., "gmail_enabled": ...}`.

### 4. Documentation, Rules & Tooling
- `AGENTS.md` at repo root and `.agents/rules/unregret.md` (with `trigger: always_on` YAML frontmatter) containing sections 0, 3, 5, and security rules.
- `docs/SPEC.md` summarizing full product & non-functional requirements.
- `docs/PROGRESS.md` and `docs/DECISIONS.md`.
- `pyproject.toml` configuring `ruff` (lint + format + type-check friendliness) and `pytest` (`DJANGO_SETTINGS_MODULE = "config.settings.dev"`).
- `.pre-commit-config.yaml` (ruff check, ruff format, trailing whitespace, EOF fixer, check-yaml, detect-private-key).
- `.github/workflows/ci.yml` running `ruff check`, `ruff format --check`, and `pytest` on push/PR (`AI_ENABLED=false`, `GMAIL_ENABLED=false`).

## Verification Plan
1. `pip-audit` passes with zero known vulnerabilities in `venv`.
2. `ruff check .` and `ruff format --check .` pass cleanly.
3. `pytest` passes (smoke checks, `/health/` and `/` with `AI_ENABLED=false` & `GMAIL_ENABLED=false`, settings split check, pure-Python `engine/` boundary test confirming no `django` import).
4. `python manage.py check` passes.
5. `pre-commit run --all-files` (or equivalent hooks check) passes cleanly.
6. Start dev server (`manage.py runserver`) and verify `/` in a real browser at `360px`, `768px`, and `1280px` widths with screenshots inspected.
7. Clean small Conventional Commits on `phase/0-setup`, no secrets tracked (`git status`, `git diff`), and stop at Phase 0 GATE.
