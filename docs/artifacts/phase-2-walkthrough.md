# Phase 2 Walkthrough: Models, Auth, and Settings

**Branch:** `phase/2-models-auth`
**Plan:** [phase-2-plan.md](./phase-2-plan.md)
**Schema:** [SCHEMA.md](../SCHEMA.md)

## What Was Built
1. **Complete Data Model & Migrations:**
   - `accounts`: `UserProfile` (role, monthly_budget, currency, locale, purposes, check_in_frequency, custom_check_in_days, quiet_hours_start/end, age_confirmed, ask_less, onboarding_completed, onboarding_step) and `PreferenceWeight` (1–5 rating per commitment or category).
   - `ledger`: `Commitment` (with max 200-char `evidence_snippet`, `confirmed` flag for review queue, Personal/Business tag), `PromisePlan` (nullable monthly use target), and `UsageEvent`.
   - `gmail_sync`: `GmailConnection` (`BinaryField` for Fernet-encrypted refresh token bytes, read-only scope, status, `last_sync`).
   - `reports`: `MonthlyReview` (per-user/commitment/month unique verdict & renewal decision).
   - `ai`: `MemoryNote` and `AiNote`.
   - `notifications`: `PromptLog` and `Notification` (unique `idempotency_key`).
   - Auto-provisioning `post_save` signal in `accounts/signals.py` creating `UserProfile` on user creation.
2. **Google Sign-In + DEBUG-Only Dev Login:**
   - Pinned `django-allauth[socialaccount]==65.22.1` (`2026-11-13`, >= 2 weeks old).
   - Configured `ACCOUNT_LOGIN_METHODS = {"email"}`, `ACCOUNT_SIGNUP_FIELDS = ["email*"]`, `SOCIALACCOUNT_LOGIN_ON_GET = False`, and Google provider with strictly basic scopes `["openid", "email", "profile"]` (`access_type: "online"`).
   - Added `/accounts/dev-login/` guarded both in URL registration and view logic by `settings.DEBUG` (returns `404` when `DEBUG=False`).
3. **Wired Onboarding, Dashboard, Settings & Delete-My-Data:**
   - `/onboarding/`: 4 single-question screens persisted to `UserProfile`, supporting `"Not now"` / `"I'll set it later"` skips, quick INR budget chips, custom cadence validation, and 18+ confirmation (`age_confirmed`).
   - `/`: Visitors see a calm Welcome page (`templates/accounts/welcome.html`) with sign-in + demo links; authenticated users see a profile-driven Dashboard (`templates/accounts/dashboard.html`) displaying modules selected in `purposes` and manual-entry mode status if under 18.
   - `/settings/`: Full profile/budget/locale editor with Indian grouping (`format_money` producing `₹1,23,456`), `ask_less` cadence toggle, and Gmail 18+ eligibility notice.
   - `/settings/delete-data/`: Requires typing `DELETE` and atomically wipes all user-owned rows across every table plus the `User` record.

## How to Run It
```powershell
.\venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py runserver
```
Open `http://127.0.0.1:8000/accounts/login/`, sign in with the **Local dev sign-in (DEBUG only)** form, complete `/onboarding/`, explore `/` and `/settings/`, or test `/settings/delete-data/`. *(Google OAuth activates automatically once `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are added to `.env`.)*

## How to Test It
All checks ran and passed cleanly after the final edit:
- `.\venv\Scripts\ruff.exe check .` -> `All checks passed!`
- `.\venv\Scripts\ruff.exe format --check .` -> `77 files already formatted`
- `.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run` -> `No changes detected`
- `.\venv\Scripts\python.exe manage.py check` -> `System check identified no issues (0 silenced).`
- `.\venv\Scripts\pytest.exe` -> `21 passed` (`tests/test_accounts.py`, `tests/test_skin.py`, `tests/test_smoke.py`, `tests/test_engine_boundary.py`), covering Google basic-scope guard, `DEBUG=False` dev-login 404 guard, 4-step onboarding & skip persistence, custom interval validation, INR `₹1,23,456` formatting, `AI_ENABLED=false` & `GMAIL_ENABLED=false`, and cross-user isolation + atomic account deletion.
- `.\venv\Scripts\pip-audit.exe` -> `No known vulnerabilities found`.
- Browser verification in Chrome at `360px`, `768px`, and `1280px` widths across Welcome, Login, Onboarding (all 4 steps), Signed-in Dashboard, Settings, and Delete-My-Data confirmed zero console errors, zero failed asset loads, and clean `360px` topbar wrapping after fixing `.header-actions` flex wrapping.

## What Remains Open
- **Gate 2 approval:** Waiting for user review (plus optional Google Cloud OAuth setup via the `NEED FROM YOU` guide) before merging `phase/2-models-auth` into `main` and tagging `v0.2`.
- **Phase 3:** Real Commitment CRUD, PromisePlan, one-tap check-in UsageEvents, 30-day timeline, and the pure-Python `engine/` rules module.
