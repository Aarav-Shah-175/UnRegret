# Phase 8 Implementation Plan: Real Monthly Report, Charts, Print & CSV Export

**Branch:** `phase/8-monthly-report`
**Source of Truth:** `docs/MASTER_PROMPT.md` (Sections 2, 3, 4.8, 6, 7 Phase 8, 9) & `AGENTS.md`

## Objective
Replace the Phase 1 sample report nav target for authenticated users with a full, real-data monthly report (`reports/`): budget vs. spent comparison, promised vs. actual usage, cost per use, worthiness verdicts, renewal recommendations, buddy summary (template fallback with optional Groq phrasing), interactive month-end confirmation inputs saved to `MonthlyReview`, vendored Chart.js bar charts + ratio bar, print-to-PDF styling, downloadable CSV export, and month-end scheduler reminders.

## Planned Changes

### 1. Report Aggregation, Month-End Save & CSV Export (`reports/services.py` & `reports/forms.py`)
- **`resolve_report_month(month_param=None, today=None)`:** Parses `YYYY-MM` safely, defaulting to the current calendar month (`day=1`), plus previous/next month helpers.
- **`build_monthly_report(user, *, month_start=None, today=None)`:**
  - Queries `Commitment` (`user=user, confirmed=True`) strictly scoped to `user`, aggregates actual `UsageEvent` counts within `[month_start, month_end]`, merges saved `MonthlyReview` records, and runs deterministic `engine/` helpers (`compute_utilization`, `compute_cost_per_use`, `normalize_monthly_cost`, `compute_worth_score`, `recommend_renewal_action`, `compute_optimism_multiplier`, and `summarize_user_allocation`).
  - Builds safe `chart_payload` (`usage` promised vs. actual counts, `budget` monthly target vs. tracked commitments vs. post-recommendation total, plus formatted currency label).
  - Generates a short calm buddy summary through `ai.gateway.phrase_note()` using strictly code-computed numbers (template fallback when `AI_ENABLED=false`).
- **`save_monthly_reviews(user, *, month_start, post_data)`:**
  - Validates submitted month-end counts (`0..60`), optional `user_rating` (`1..5`), `verdict` (`worth_it | okay | regret`), and `renew_decision` (`renew | downgrade | pause | cancel`) per owned item, saving atomically into `MonthlyReview`.
- **`render_monthly_report_csv(report)`:**
  - Streams UTF-8 CSV with spreadsheet formula-injection neutralization (`_safe_csv_cell`) covering per-item metrics, saved verdicts, and renewal choices.

### 2. Views, Routes & Month-End Notification Hook (`reports/` + `notifications/` + `config/`)
- Routes in `reports/urls.py` mounted in `config/urls.py`:
  - `GET / POST /reports/` (`reports:monthly`, `@login_required`)
  - `GET /reports/export.csv` (`reports:export_csv`, `@login_required`)
- Wire signed-in `Report` link in `templates/base.html` to `reports:monthly` (keeping `skin_report` for visitors).
- Update `notifications/services.py` (`run_scheduled_jobs`) with `_schedule_monthly_report_for_user()` to queue idempotent `Notification.Kind.MONTHLY_REPORT` alerts near month end.

### 3. Accessible Flat UI, Chart.js & Print Styles (`templates/reports/monthly.html`, `static/js/charts.js`, `static/css/app.css`)
- Reuse vendored `static/vendor/chart.umd.min.js` and `static/js/charts.js` (make currency label dynamic via `payload.budget.datasetLabel`).
- Reuse existing `[data-print-report]`, `[data-stepper]`, `.ratio-bar`, `.data-table`, and `@media print` CSS rules; ensure clean accessible print output and responsive table/stepper layout at `360px`, `768px`, and `1280px`.

### 4. Automated & Browser Verification
- Write `tests/test_reports.py` covering auth guard, real monthly metrics & Chart.js JSON payload, month-end form submission persisting to `MonthlyReview`, offline `AI_ENABLED=false` & `GMAIL_ENABLED=false` operation, formula-safe CSV export, `MONTHLY_REPORT` notification idempotency, and cross-user isolation (`404`/no data bleed).
- Run `pre-commit run --all-files`, `ruff check .`, `ruff format --check .`, `manage.py check`, `makemigrations --check --dry-run`, `pytest`, `pip-audit`, and Chrome visual QA at `360px`, `768px`, and `1280px`.
