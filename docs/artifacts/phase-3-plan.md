# Phase 3 Implementation Plan: Ledger and Rules Engine

**Branch:** `phase/3-ledger-engine`
**Target tag upon approval:** `v0.3`
**Prerequisites:** Gate 2 approved (`v0.2` tagged and pushed to `main`).

## Goal
Build the deterministic pure-Python worthiness rules engine in `engine/` (zero Django imports) alongside full database-backed Commitment management in `ledger/`: manual add, edit, close/cancel, post-creation monthly promise prompt, one-tap check-in usage events, regret-window alerts, and the 30-day upcoming payments timeline on Dashboard and Ledger.

## Architecture & Scope

### 1. Pure-Python Rules Engine (`engine/`)
Documented in `docs/WORTH_ENGINE.md` and enforced free of Django imports via `tests/test_engine_boundary.py`:
- `engine/rules.py`:
  - `compute_utilization(actual_uses, promised_uses, cap=1.5)`
  - `compute_cost_per_use(price_per_cycle, actual_uses)`
  - `compute_optimism_multiplier(past_ratios, min_data_points=3)` -> returns `"too early to tell"` when fewer than 3 data points exist
  - `evaluate_regret_window(cancel_deadline, today, utilization, alert_days=(30, 14, 7, 1))`
  - `get_role_config(role, overrides=None)` -> configurable thresholds (`student` 50% + strict budget sensitivity, `employee` 40%, `business` 40% + Personal/Business separation without tax advice, `other` 40%); changes thresholds/tone only, never the math
  - `has_sufficient_pattern_data(data_points, minimum=3)`

### 2. Ledger Services, Forms & Views (`ledger/`)
All queries strictly scoped to `request.user`:
- `ledger/services.py`:
  - `list_user_commitments(user, status_filter=..., scope_filter=...)`
  - `get_user_commitment_or_404(user, pk)`
  - `create_commitment_for_user(user, data)`
  - `update_commitment_for_user(commitment, data)`
  - `set_promise_plan(commitment, promised_uses)` (supports `None` for `"Not sure yet"`)
  - `record_usage_checkin(user, commitment, choice, count=1, event_date=None)` (logs `UsageEvent` and `PromptLog`)
  - `close_commitment(commitment, new_status)` (`cancelled` or `renewed`)
  - `get_upcoming_timeline(user, today=None, window_days=30)`
  - `summarize_user_dashboard(user, today=None)` -> builds Dashboard metrics, active regret-window alerts, optimism multiplier, check-in target, and 30-day timeline using `engine/rules.py`
- Routes (`ledger/urls.py`, mounted at `/ledger/`):
  - `GET /ledger/` — Real Regret Ledger cards with status & Business/Personal filters + empty state
  - `GET/POST /ledger/add/` — Manual commitment creation
  - `GET/POST /ledger/<int:pk>/promise/` — Single-question monthly use goal (stepper, quick chips, `"Not sure yet"`)
  - `GET /ledger/<int:pk>/` — Commitment detail (promise vs reality bar, regret window banner, check-in controls, usage log, close action)
  - `GET/POST /ledger/<int:pk>/edit/` — Edit commitment & promise
  - `POST /ledger/<int:pk>/checkin/` — HTMX / POST one-tap check-in (`Yes`, `No`, or `N` uses)
  - `POST /ledger/<int:pk>/close/` — Mark commitment `Cancelled` or `Renewed`
- Wired Dashboard (`GET /` for authenticated users): shows real active commitments, upcoming 30-day timeline, regret-window alerts, one-tap check-in widget, and optimism multiplier (`"Too early to tell"` until 3+ data points).

## Verification Plan
1. Unit tests in `tests/test_engine.py` covering every edge case: utilization capping at 1.5, zero/null promises, zero-use division guard on cost per use, optimism multiplier minimum-3 rule, regret window 30/14/7/1 boundaries, role threshold adjustments, and configurable threshold overrides.
2. Integration & security tests in `tests/test_ledger.py` covering manual add -> promise prompt -> edit -> check-ins -> close, 30-day timeline filtering, business-owner Personal vs Business split, cross-user 404 isolation (User A cannot view/edit/promise/checkin/close User B's commitments), and `AI_ENABLED=false` / `GMAIL_ENABLED=false`.
3. `ruff check .`, `ruff format --check .`, `python manage.py check`, `pytest`, `pip-audit`, and Chrome screenshots at `360px`, `768px`, and `1280px` across real Ledger, Add, Promise, Detail, and Dashboard screens.
