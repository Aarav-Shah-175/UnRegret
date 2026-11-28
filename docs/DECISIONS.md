# Architectural Decisions

## ADR-001: Python 3.12 Virtual Environment via `py -3.12`
- **Context:** The host machine has Python 3.10 on default `PATH` and Python `3.12.10` via the Windows `py` launcher.
- **Decision:** Create `venv/` explicitly with `py -3.12 -m venv venv` and target `py312` in `pyproject.toml` and CI.
- **Why:** Satisfies Python 3.12+ and Django 6.1 compatibility without altering global `PATH`.

## ADR-002: Split Settings (`config.settings.{base,dev,prod}`)
- **Context:** Local dev, CI tests, and production have different security and storage requirements.
- **Decision:** Keep shared defaults and feature flags in `base.py`, SQLite/console email/dev-only key fallback in `dev.py`, and strict env requirements + HTTPS/cookie hardening in `prod.py`. `manage.py` and `pytest` default to `config.settings.dev`; `wsgi.py`/`asgi.py` default to `config.settings.prod`.
- **Why:** Prevents accidental `DEBUG=True` or missing HTTPS settings in production while letting tests and dev run cleanly out of the box.

## ADR-003: Pure-Python `engine/` Outside `INSTALLED_APPS`
- **Context:** Worthiness, optimism multiplier, allocation ratios, and renewal rules must be deterministic and fast to test.
- **Decision:** Keep `engine/` as a standalone Python package with zero `django` imports, enforced via AST test (`tests/test_engine_boundary.py`).
- **Why:** Ensures numbers always come from testable code with no framework coupling.

## ADR-004: Explicit Token File Patterns in `.gitignore`
- **Context:** `.gitignore` must block OAuth/Gmail token files while preserving Phase 1's `tokens.css`.
- **Decision:** Ignore specific patterns (`token.json`, `token.pickle`, `tokens.json`, `*.token`, `*oauth*token*`, `client_secret*.json`, `credentials*.json`) rather than a wildcard `*token*`.
- **Why:** Protects credentials without hiding design-system CSS files.

## ADR-005: Phased Pinned Dependencies (>= 2 Weeks Old)
- **Context:** Master prompt prefers stable package releases at least two weeks old and clean `pip-audit`.
- **Decision:** Pin runtime packages needed now (`Django==6.1.3`, `django-environ==0.14.0`, `dj-database-url==3.1.2`, `whitenoise==6.12.0`, `gunicorn==27.0.1`, `psycopg[binary]==3.3.9`, `cryptography==50.0.2`, `pydantic==2.14.3`) plus dev tools (`pytest==9.2.0`, `pytest-django==4.14.0`, `ruff==0.17.5`, `pre-commit==4.7.0`, `pip-audit==2.10.1`), all released on or before `2026-11-12`. Phase-specific SDKs (`django-allauth`, `groq`, Google APIs) will be added and audited in Phases 2, 5, and 6.
- **Why:** Keeps Phase 0 lean and auditable while honoring the 2-week release age rule.

## ADR-006: WCAG AA Semantic Tint & Ink Tokens Alongside Flat Palette
- **Context:** Direct small body text on `#F0735A` coral (3.96:1 with `#3B3A36`) or `#6BAE8A` green (4.36:1 with `#3B3A36`) falls below WCAG AA's 4.5:1 threshold for normal text.
- **Decision:** Keep the exact flat brand tokens (`--color-coral: #F0735A`, `--color-green: #6BAE8A`) for borders, progress/ratio segments, and chart bars, while pairing text badges and alert cards with accessible surface tints (`#FCE7E2`, `#E4F1E9`) and darker semantic inks (`#A63B24` at 5.96:1, `#1E5B3E` at 7.45:1) plus icons so status never relies on color alone.
- **Why:** Preserves the exact brand palette while guaranteeing WCAG AA readability.

## ADR-007: Self-Hosted Frontend Assets & CSP-Safe External JS
- **Context:** No external CDNs and strict CSP (no inline scripts) are required.
- **Decision:** Vendor `DM Sans` (`@fontsource/dm-sans@5.3.0`), `htmx.org@2.0.11`, `chart.js@4.6.1`, and `lucide-static@1.73.0` SVG paths directly into `static/` and `templates/partials/icon.html`. Pass dynamic chart payloads via Django's `json_script` and run all UI behavior from deferred external scripts (`app.js`, `charts.js`).
- **Why:** Eliminates third-party CDN dependencies, satisfies strict CSP, and prevents layout/FOUT issues offline.


## ADR-008: `django-allauth` 65.x Basic Scopes & Dual Guard on Dev Login
- **Context:** Google Sign-In needs `openid`, `email`, and `profile` only (separate from optional Phase 6 `gmail.readonly`), while local development must stay unblocked before OAuth keys exist.
- **Decision:** Configure `django-allauth[socialaccount]==65.22.1` using modern 65.x `ACCOUNT_LOGIN_METHODS`/`ACCOUNT_SIGNUP_FIELDS` settings, populate Google `APP` credentials only when both env vars are present, and guard `/accounts/dev-login/` both at URL registration and inside `dev_login_view` with `settings.DEBUG`.
- **Why:** Prevents accidental exposure of passwordless dev login even if settings are dynamically overridden, and guarantees Gmail permissions are never requested at sign-in.

## ADR-009: Deterministic INR/Western Currency Formatting in Python
- **Context:** OS-level `locale.setlocale` varies across Windows and Linux containers and is not thread-safe.
- **Decision:** Implement deterministic Indian lakh/crore (`₹1,23,456`) and standard comma grouping in `accounts.services.format_money`.
- **Why:** Produces consistent INR and multi-currency display across local dev, CI, and production servers.
