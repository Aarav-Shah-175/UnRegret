# UnRegret — Product & Technical Specification

Source of truth: [MASTER_PROMPT.md](./MASTER_PROMPT.md).

## 1. Product Identity & Scope
- **Purpose:** A regret and worthiness tracker for subscriptions, bills, and memberships for adults 18+. Records what the user promised themselves ("I'll go to the gym 12 days this month"), compares it against real usage, tracks cancel/return/renewal deadlines (regret windows), and recommends whether each commitment is worth keeping.
- **Tone:** Warm, calm, supportive older sibling. Never shaming, never moralizing, never a bank or dense spreadsheet.
- **Not a chatbot:** No chat page and no open-ended chat thread. AI appears only as short "notes from your buddy" on specific items, tap-based replies, and at most one single-question "Ask about this" box scoped to a single commitment.
- **Feature flags:** `AI_ENABLED` and `GMAIL_ENABLED`. The full product must remain completely usable when both are `false`.
- **Brand configurability:** App name comes from `APP_NAME` in settings (default `UnRegret`).
- **Disclaimers & neutrality:** Never favor any category over another. Explicitly state in UI and AI prompts that UnRegret does not give financial, legal, or professional advice.
- **Out of scope:** Chat pages, bank connections, payment processing, native mobile apps, ML training on user data, ads, affiliate links, auto-cancelling subscriptions, sending/deleting/modifying email.

## 2. Tech Stack
- **Backend:** Python 3.12+, Django 6.1+, `django-environ`, `dj-database-url` (SQLite in dev, Postgres-ready via `DATABASE_URL`), WhiteNoise, Gunicorn.
- **Auth & Google (Phases 2 & 6):** `django-allauth` (Google sign-in with `openid`, `email`, `profile`), incremental `gmail.readonly` consent via `google-api-python-client` & `google-auth`, Fernet encryption (`cryptography`) for stored refresh tokens.
- **AI (Phase 5):** Official Groq Python SDK behind `ai/gateway.py`, Pydantic output validation, strict number checking, template fallbacks.
- **Frontend:** Django templates, HTMX, minimal vanilla JS, vendored Chart.js (no CDN), plain CSS with custom properties (`tokens.css`), vendored inline SVG icons (Lucide), self-hosted fonts.
- **Quality & Ops:** `pytest`, `pytest-django`, `ruff`, `pre-commit`, `pip-audit`, type hints everywhere, GitHub Actions CI, idempotent `run_scheduled_jobs` management command (no Redis/Celery).

## 3. Architecture & Modules
- `config/`: Django project configuration, split settings (`base`, `dev`, `prod`), root URLs, WSGI/ASGI.
- `accounts/`: User profiles (`role`, `monthly_budget`, `currency`, `locale`, `purposes`, `check_in_frequency`, `quiet_hours`, `age_confirmed`), onboarding, preference weights, settings, data export/deletion.
- `ledger/`: Commitments, promise plans, usage events, "Check these" review queue, check-ins, upcoming 30-day timeline, Regret Ledger cards.
- `engine/`: Pure-Python rules engine (**zero Django imports**). Computes utilization, cost per use, optimism multiplier, worth score `w`, regret windows (`30/14/7/1` days), role thresholds (Student / Employee / Business owner / Other), allocation ratios, and renewal verdicts (`Renew / Downgrade / Pause / Cancel`).
- `ai/`: `gateway.py` (`extract_bill`, `phrase_note`, `summarize_memory`), PII redactor, Pydantic schemas, number-consistency checker, rate limits/token budget/cache, template fallbacks, `MemoryNote`, `AiNote`, golden evaluation set (`tests/golden/`).
- `gmail_sync/`: Optional read-only Gmail connector, encrypted refresh token storage, rules-first parser + redacted Groq extraction, disconnect/revoke/delete controls.
- `reports/`: Monthly review generation, user month-end input, Chart.js datasets, print-friendly PDF stylesheet, CSV export.
- `notifications/`: Question etiquette rate limiting (`PromptLog`, default max 2/day, cooldowns), scheduled job runner (`run_scheduled_jobs`), in-app alerts, email notifications.

## 4. Design System Rules
- **No gradients anywhere.** Flat colors only.
- **No rounded buttons.** Buttons and form controls use `border-radius: 0`. Cards may use at most `4px` radius. No pill shapes.
- **Palette:**
  - Cream background: `#FBF6EE`
  - Deep teal (primary): `#0F5257`
  - Warm coral (alerts/deadlines): `#F0735A`
  - Soft green (good outcomes): `#6BAE8A`
  - Warm gray text: `#3B3A36`
- **Contrast & Accessibility:** WCAG AA contrast, labeled inputs, visible focus indicators, keyboard navigation, no color-only meaning, `prefers-reduced-motion` support.
- **Responsive Layout:** Mobile-first; bottom tab bar on phone, left sidebar on laptop; verified at `360px`, `768px`, and `1280px`.

## 5. Core Functional Milestones
- **Phase 0:** Repo, tooling, split settings, app skeletons, rules, CI.
- **Phase 1:** Design system & clickable skin with sample data (`360/768/1280px`).
- **Phase 2:** Models, Google auth + dev-only login fallback, onboarding, settings, delete-my-data.
- **Phase 3:** Ledger CRUD, promises, check-ins, timeline, pure-Python `engine/` + unit tests.
- **Phase 4:** Worth score, live allocation sliders, renewal recommendations, template buddy notes.
- **Phase 5:** Groq gateway, redaction, golden tests, paste-a-receipt queue, persistent memory.
- **Phase 6:** Feature-flagged read-only Gmail connect, sync, rules+Groq parsing, revoke/delete.
- **Phase 7:** `run_scheduled_jobs` idempotent reminders & alerts.
- **Phase 8:** Monthly report, month-end user verdict, Chart.js visuals, print CSS, CSV export.
- **Phase 9:** Security hardening, CSP (no inline scripts), row-level isolation tests, accessibility/QA, `seed_demo`, E2E test.
- **Phase 10:** Production deployment guide, pilot checklist, `v1.0` tag.
