# Phase 8 Walkthrough: Real Monthly Report, Charts, Print & CSV Export

**Branch:** `phase/8-monthly-report`
**Plan:** [phase-8-plan.md](./phase-8-plan.md)

## What Was Built

### 1. Calendar-Month Aggregation, Verdicts & Safe CSV (`reports/services.py`)
- **`resolve_report_month()`:** Resolves `?month=YYYY-MM` safely with `Prev` / `Next` and HTML5 `<input type="month">` navigation.
- **`build_monthly_report()`:**
  - Queries confirmed commitments scoped strictly to `user` (`Commitment`), sums `UsageEvent` counts strictly within `[month_start, month_end]`, and merges saved `MonthlyReview` overrides.
  - Evaluates deterministic `engine/` metrics (`compute_utilization`, `compute_cost_per_use`, `normalize_monthly_cost`, `compute_worth_score`, `recommend_renewal_action`, `compute_optimism_multiplier`, and `compute_budget_allocation`).
  - Generates a warm buddy summary through `ai.gateway.phrase_note()` using strictly code-computed numbers (with deterministic template fallback when `AI_ENABLED=false` and strict number verification when `AI_ENABLED=true`).
  - Outputs `chart_payload` via `json_script:"report-chart-data"` for Chart.js promised-vs-actual and budget-vs-spent bar charts plus discretionary ratio bar slices.
- **`save_monthly_reviews()`:** Persists submitted usage counts (`0..60`), optional `user_rating` (`1..5`), `verdict` (`worth_it | okay | regret`), and `renew_decision` (`renew | downgrade | pause | cancel`) into `MonthlyReview`.
- **`render_monthly_report_csv()`:** Streams UTF-8 CSV exports with `_safe_csv_cell()` prefixing formula-injection characters (`=`, `+`, `-`, `@`, tab, CR).

### 2. Views, Routes, Navigation & Dynamic Chart Labels
- Mounted `reports.urls` in `config/urls.py`:
  - `GET / POST /reports/` (`reports:monthly`, `@login_required`)
  - `GET /reports/export.csv` (`reports:export_csv`, `Content-Disposition: attachment; filename="unregret-report-YYYY-MM.csv"`)
- Updated `templates/base.html` so authenticated users clicking **Report** go to `/reports/` while visitors still reach `/skin/report/`.
- Updated `static/js/charts.js` (`payload.budget.datasetLabel || "Amount"`) using vendored `static/vendor/chart.umd.min.js` (`prefers-reduced-motion` aware, flat palette tokens `#0F5257`, `#6BAE8A`, `#F0735A`).
- Built `templates/reports/monthly.html` with `- / +` `[data-stepper]` controls, worth ratings, verdict/renewal selectors, `Print / Save PDF` (`[data-print-report]` + `@media print`), `Download CSV`, and friendly empty-month states.

### 3. Month-End Notification Scheduler Hook (`notifications/services.py`)
- Added `_schedule_monthly_report_for_user()` to `run_scheduled_jobs()` so month-end dates (last 2 days of a month or first 3 days of a new month for prior activity) create idempotent `Notification(kind="monthly_report")` alerts linking directly to `/reports/?month=YYYY-MM` unless already reviewed.
- Adjusted `tests/test_notifications.py` scheduler date fixtures to mid-month (`Dec 10`/`Dec 11`) so check-in/quiet-hours tests isolate from month-end triggers.

### 4. Automated Tests (`tests/test_reports.py`)
- `test_reports_require_auth_and_render_calm_empty_state`
- `test_monthly_report_aggregates_month_events_saves_reviews_and_exports_csv` (includes CSV `=CMD` formula injection test)
- `test_monthly_report_cross_user_isolation_and_ai_phrasing`
- `test_month_end_scheduler_creates_idempotent_monthly_report_notification`

## Verification Results
- `.\venv\Scripts\pre-commit.exe run --all-files`, `.\venv\Scripts\ruff.exe check .`, `.\venv\Scripts\ruff.exe format --check .`, `manage.py check`, `makemigrations --check --dry-run` -> clean (`119 files`).
- `.\venv\Scripts\pytest.exe` -> **83 passed** (`AI_ENABLED=False` and `GMAIL_ENABLED=False` offline defaults verified).
- `.\venv\Scripts\pip-audit.exe` -> `No known vulnerabilities found`.
- Browser QA on Chrome across `/reports/` (`360x800`, `768x900`, `1280x850` + live `[data-stepper]` increment & `"Save month-end review"` form persistence + `/reports/?month=2026-10`) -> zero JS/console errors, Chart.js assets HTTP `200`/`304`, live Groq buddy summary verified, and zero page overflow.

## Still Open (Phase 9+)
- **Phase 9:** Hardening & polish (production HTTPS/cookie/CSP checks, auth & AI rate-limit hardening, privacy & data-export/consent page pass, accessibility & performance audit, friendly `404`/`500` templates, `seed_demo` management command, and full end-to-end journey test).
- **Phase 10:** Deployment & pilot (`DEPLOY.md`, `PILOT_CHECKLIST.md`, `v1.0`).
