# Phase 2 Implementation Plan: Models, Auth, and Settings

**Branch:** `phase/2-models-auth`
**Target tag upon approval:** `v0.2`
**Prerequisites:** Gate 1 approved (`v0.1` tagged on `main`).

## Goal
Implement the complete relational data model across all UnRegret apps, configure Google Sign-In (`django-allauth` with `openid`, `email`, `profile` scopes only), provide a `DEBUG`-only dev login fallback until real OAuth keys are supplied, and wire onboarding, user settings (including INR formatting & quiet hours), and full delete-my-data controls strictly scoped to `request.user`.

## Data Model & Schema Documentation
Document all models, fields, constraints, and indexes in `docs/SCHEMA.md`:
- `accounts`: `UserProfile`, `PreferenceWeight`
- `ledger`: `Commitment`, `PromisePlan`, `UsageEvent`
- `gmail_sync`: `GmailConnection` (Fernet-encrypted refresh token bytes, read-only scope)
- `reports`: `MonthlyReview`
- `ai`: `MemoryNote`, `AiNote`
- `notifications`: `PromptLog`, `Notification`

## Authentication & Onboarding
1. **Dependencies:** Pin `django-allauth[socialaccount]==65.22.1` (released `2026-11-13`, >= 2 weeks old) and audit with `pip-audit`.
2. **Google Sign-In (`django-allauth` 65.x settings):**
   - `ACCOUNT_LOGIN_METHODS = {"email"}`, `ACCOUNT_SIGNUP_FIELDS = ["email*"]`, `ACCOUNT_EMAIL_VERIFICATION = "none"`.
   - `SOCIALACCOUNT_PROVIDERS["google"]` requests only `["openid", "email", "profile"]` (`access_type: "online"`).
   - Loads `"APP"` from `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` only when non-empty.
   - Login triggered via `POST` (`SOCIALACCOUNT_LOGIN_ON_GET = False`) for CSRF protection.
3. **DEBUG-only Dev Login:**
   - Route `/accounts/dev-login/` registered only when `settings.DEBUG` is `True` (guarded inside the view too) so local development and automated tests work cleanly without OAuth credentials.
4. **Wired Onboarding (`/onboarding/`):**
   - `@login_required`, single-question steps (1: Role, 2: Monthly budget + currency + quick chips, 3: Purposes multi-select, 4: Check-in frequency + custom days + quiet hours + 18+ confirmation).
   - Every question skippable ("Not now") while persisting step progress; under-18 users are flagged manual-only (no Gmail eligibility).
5. **Wired Settings & Delete-My-Data (`/settings/`, `/settings/delete-data/`):**
   - Edit all `UserProfile` fields, inspect INR `₹1,23,456` currency formatting, adjust `ask_less`, and permanently erase user account + all related data after explicit confirmation.

## Verification Plan
1. Cross-user isolation tests proving user A cannot view or modify user B's profile, preferences, or deletion flow.
2. Tests verifying `/accounts/dev-login/` is disabled/404 when `DEBUG=False`.
3. Tests verifying onboarding, skip state persistence, settings updates, `age_confirmed` Gmail eligibility guard, `AI_ENABLED=false`, and `GMAIL_ENABLED=false`.
4. Run `ruff check .`, `ruff format --check .`, `python manage.py makemigrations --check --dry-run`, `python manage.py check`, `pytest`, `pip-audit`, and Chrome screenshots at `360px`, `768px`, and `1280px` across Login, Onboarding, Settings, and Delete-Data screens.
5. Print a `NEED FROM YOU` guide for Google Cloud OAuth setup and `.env` variables at Gate 2.
