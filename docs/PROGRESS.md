# UnRegret Progress

## Current Status
- **Active Phase:** Phase 2 — Models, auth, and settings (awaiting Gate 2 review)
- **Active Branch:** `phase/2-models-auth`
- **Latest Tag:** `v0.1` (pushed `main`, `v0.0`, `v0.1` to `origin`)

## Completed
- [x] **Phase 0 (`v0.0`):** Repo setup, `.gitignore`, Python 3.12 `venv/`, split settings, app skeletons, pure-Python `engine/`, `SPEC.md`, `AGENTS.md`, Antigravity rules, CI, and baseline checks.
- [x] **Phase 1 (`v0.1`):** Flat design system (`tokens.css`, `app.css`), self-hosted `DM Sans` / `HTMX` / `Chart.js` / `Lucide` icons, and all 8 clickable sample-data screens verified at `360px`, `768px`, and `1280px`.
- [x] **Phase 2:**
  - Wrote [phase-2-plan.md](./artifacts/phase-2-plan.md) and [SCHEMA.md](./SCHEMA.md).
  - Pinned `django-allauth[socialaccount]==65.22.1` and verified `pip-audit` clean.
  - Implemented all models (`UserProfile`, `PreferenceWeight`, `Commitment`, `PromisePlan`, `UsageEvent`, `GmailConnection`, `MonthlyReview`, `MemoryNote`, `AiNote`, `PromptLog`, `Notification`) and migrations.
  - Wired Google Sign-In (basic `openid`, `email`, `profile` scopes only), `DEBUG`-only dev login, 4-step onboarding, profile-driven dashboard, settings with INR `₹1,23,456` formatting, and atomic delete-my-data.
  - Verified `pytest` (`21 passed`, including cross-user isolation and `DEBUG=False` guards), `ruff`, `makemigrations --check`, `pip-audit`, and Chrome screenshots across `360px`, `768px`, and `1280px`.
  - Wrote [phase-2-walkthrough.md](./artifacts/phase-2-walkthrough.md).

## Next Up
- Merge `phase/2-models-auth` into `main`, tag `v0.2`, and push to `origin` once Gate 2 is approved.
- **Phase 3:** Commitment manual add/edit/close, promises, check-ins, 30-day timeline, and pure-Python `engine/` functions + unit tests.
