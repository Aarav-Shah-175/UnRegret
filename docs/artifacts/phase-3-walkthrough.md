# Phase 3 Walkthrough: Ledger and Rules Engine

**Branch:** `phase/3-ledger-engine`
**Plan:** [phase-3-plan.md](./phase-3-plan.md)
**Engine Specs:** [WORTH_ENGINE.md](../WORTH_ENGINE.md)

## What Was Built

### 1. Pure-Python Worthiness Rules Engine (`engine/`)
Implemented cleanly with **zero Django imports** (enforced by `tests/test_engine_boundary.py`) and documented in `docs/WORTH_ENGINE.md`:
- `engine/rules.py` & `engine/__init__.py`:
  - `compute_utilization(actual_uses, promised_uses, cap=1.5)` — returns `actual / promised` capped at `1.5`, or `None` when no positive promise exists.
  - `compute_cost_per_use(price_per_cycle, actual_uses)` — computes `price / max(actual_uses, 1)` rounded half-up to 2 decimal places (`Decimal`).
  - `normalize_monthly_cost(amount, billing_cycle)` — converts `weekly`, `monthly`, `quarterly`, `yearly`, and `one_time` items cleanly into monthly burdens.
  - `has_sufficient_pattern_data(data_points, minimum=3)` and `compute_optimism_multiplier(past_ratios, min_data_points=3)` — refuses to claim a pattern below 3 items (`"Too early to tell"`).
  - `evaluate_regret_window(cancel_deadline, today, utilization, alert_days=(30, 14, 7, 1), renewal_threshold=0.40)` — produces urgency-tiered alerts inside active cancel windows (`<=30`, `<=14`, `<=7`, `<=1`, `0` days left) paired with live utilization percentages.
  - `get_role_config(role, thresholds=..., overrides=...)` — configurable thresholds (`student` 50% + strict sensitivity + student-plan hint; `employee` 40%; `business` 40% + Personal/Business separation with explicit no-tax-advice note; `other` 40%). Changes thresholds and copy tone only, never core formulas.

### 2. Regret Ledger CRUD, Promises, Check-ins & Dashboard (`ledger/`, `config/`)
Every service and view query is strictly scoped to `request.user` (`get_user_commitment_or_404`):
- **Manual Add / Edit (`/ledger/add/`, `/ledger/<id>/edit/`):** Clean `CommitmentForm` with accessible hints above inputs, `:user-invalid` post-interaction error styling, native `<input type="date">` pickers, profile currency defaults, and Business/Personal separation for Business owners.
- **Monthly Promise Prompt (`/ledger/<id>/promise/`):** Redirects immediately after adding a recurring commitment with `"How many days do you plan to use <merchant> in a month?"`, preset chips (`2`, `4`, `8`, `12`, `20`, `30`), accessible numeric `-`/`+` stepper, and a zero-guilt `"Not sure yet"` skip button.
- **One-Tap HTMX Check-ins (`POST /ledger/<id>/checkin/`):** Records real `UsageEvent` entries (`Yes (+1)` or custom `How many times?`) and `PromptLog` records (`No` sets `skipped=True` without adding usage). Uses HTMX `hx-swap-oob="outerHTML"` to update the check-in progress bar, regret-window alert banner, cost per logged use, and recent check-ins together without full page reloads (while remaining functional with regular POST redirects if JS/HTMX is inactive).
- **Explicit Closing (`POST /ledger/<id>/close/`):** Declarative `<dialog>` modal (`Mark Cancelled` / `Mark Renewed` / `Keep active`) with `type="button"` close control and full manual control (no auto-cancel).
- **Wired Dashboard (`GET /`):** Displays live check-in card, active open regret-window alerts, 30-day upcoming payments timeline, `"Too early to tell"` -> optimism multiplier progression across `< 3` vs `3+` items, Business vs Personal split, and non-advice disclaimer.

### 3. Tests Added
- `tests/test_engine.py`: 12 unit test cases covering utilization caps, zero-use cost division guard, cycle normalization, minimum-3 optimism protection, exact 30/14/7/1 regret-window checkpoints, configurable thresholds, and role overrides.
- `tests/test_ledger.py`: 8 integration & security tests covering authentication gates, recurring promise vs `"Not sure yet"`, one-time items, edit/HTMX OOB check-ins/closing, 30-day upcoming timeline filtering, student/business role behaviors, full 404 cross-user isolation across every route, and end-to-end execution with `AI_ENABLED=false` and `GMAIL_ENABLED=false`.

## How to Run Locally
1. Ensure `.env` exists (copy `.env.example` if needed) and activate `venv\Scripts\Activate.ps1`.
2. Start the server: `.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000`
3. Open `http://127.0.0.1:8000/`, sign in (using Google Sign-In or `dev-login` when `DEBUG=True`), then visit `/ledger/` and `/ledger/add/`.

## How We Tested & Verified
- `.\venv\Scripts\ruff.exe check .` -> all checks passed.
- `.\venv\Scripts\ruff.exe format --check .` -> 84 files already formatted.
- `.\venv\Scripts\python.exe manage.py check` & `makemigrations --check --dry-run` -> zero issues, no pending migrations.
- `.\venv\Scripts\pytest.exe` -> **41 passed**.
- `.\venv\Scripts\pip-audit.exe` -> zero known vulnerabilities found.
- Live Chrome QA at `360px`, `768px`, and `1280px` across `/ledger/` (empty + populated), `/ledger/add/`, `/ledger/<id>/promise/`, `/ledger/<id>/` (HTMX OOB `Yes (+1)` & `<dialog>` modal), and `/` signed-in Dashboard -> zero console errors, `0px` button/input border radius, flat colors, zero horizontal overflow.

## Still Open (Next Phases)
- **Phase 4:** Weighted worthiness scores (`w`), Re-allocate discretionary budget sliders + stacked ratio bar (`ledger` / `accounts`), Renew/Downgrade/Pause/Cancel decisions, and Monthly Review Chart.js report.
- **Phase 5:** Redacted Groq SDK gateway (`ai/gateway.py`), Pydantic validation, fallback templates, `"Paste a receipt"`, and `"Check these"` review queue.
