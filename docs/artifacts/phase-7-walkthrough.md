# Phase 7 Walkthrough: Scheduler, Question Etiquette & Calm Reminders

**Branch:** `phase/7-notifications`
**Plan:** [phase-7-plan.md](./phase-7-plan.md)

## What Was Built

### 1. User Profile Cadence & Email Preferences (`accounts/`)
- Added `email_reminders_enabled` (`BooleanField(default=True)`) and `next_reminder_at` (`DateTimeField(null=True, blank=True)`) to `UserProfile` via `accounts/migrations/0002_userprofile_email_reminders_enabled_and_more.py` and documented them in `docs/SCHEMA.md`.
- Exposed **"Send calm email summaries for due alerts (in-app inbox always stays on)"** on `UserSettingsForm` (`accounts/forms.py`, `accounts/views.py`, `templates/accounts/settings.html`) and cleared stale `next_reminder_at` values when preferences update (`accounts/services.py`).

### 2. Pure Cadence & Quiet-Hours Rules (`notifications/cadence.py`)
- **`interval_days_for_profile()`:** Maps `daily` (`1`), `every_2_days` (`2`), `every_5_days` (`5`), `weekly` (`7`), and `custom` (`1..30`), doubling cadence (`min 2` days) when `ask_less=True`.
- **`max_daily_prompts_for_profile()`:** Caps prompts at `2` per day by default and `1` per day when `ask_less=True`.
- **`skip_cooldown_days_for_profile()`:** Enforces skipped-item cooldowns (`max(interval_days, 2)` days, or `max(interval_days * 2, 4)` when `ask_less=True`).
- **`is_within_quiet_hours()`:** Handles both overnight windows (`22:00–08:00`) and same-day windows cleanly.

### 3. Question Etiquette & Skippable Check-Ins (`notifications/etiquette.py` + `ledger/`)
- Added `evaluate_checkin_etiquette()` to choose at most one check-in commitment per view/run while obeying daily caps, skip cooldowns, user cadence intervals, and "never repeat the same commitment twice in a row" when alternatives exist.
- Added `"Skip for now"` (`choice="skip"`) to `CheckinForm` (`ledger/forms.py`), `record_usage_checkin()` (`ledger/services.py`), and `templates/ledger/partials/checkin_widget.html`, alongside an explicit 1-line explanation of why we ask.
- Updated `summarize_user_dashboard()` (`ledger/services.py`) and `templates/accounts/dashboard.html` so catching up on daily limits shows a calm **"All caught up for now"** card rather than the zero-item onboarding state.

### 4. Idempotent Scheduled Jobs & Console Email Dispatch (`notifications/services.py` + `run_scheduled_jobs`)
- Created `python manage.py run_scheduled_jobs` (`--now`, `--user-id`, `--dry-run`, `--skip-gmail`, `--skip-memory`) backed by `run_scheduled_jobs()`.
- Executes five idempotent streams across active users:
  1. **Check-in reminders (`Notification.Kind.CHECKIN`)** aligned to user cadence, `next_reminder_at`, and etiquette (`checkin:<user_id>:<day>:<commitment_id>`).
  2. **Regret-window alerts (`Notification.Kind.REGRET_WINDOW`)** via `engine.evaluate_regret_window` at `30`, `14`, `7`, and `1` day checkpoints (`regret:<user_id>:<item_id>:cp<cp>:<deadline>`).
  3. **Renewal reminders (`Notification.Kind.RENEWAL`)** for recurring commitments due within `7` days (`renewal:<user_id>:<item_id>:<due_date>`) with `engine.recommend_renewal_action` guidance.
  4. **Optional read-only Gmail sync:** Runs only when `GMAIL_ENABLED=True`, `18+` is confirmed, `status=CONNECTED`, and cooldown elapsed (`6h`, or `24h` when `ask_less=True`); queues a weekly `GMAIL_RECONNECT` alert if token access expired.
  5. **Memory summarization:** Refreshes `MemoryNote(kind="summary")` after a `7`-day cooldown when newer notes/usage events arrive, working offline with `AI_ENABLED=false` via deterministic templates.
- **Quiet-hours-safe delivery & Brevo SMTP support:** Holds `Notification.sent_at=None` during quiet hours; outside quiet hours, batches pending user alerts into one calm plain-text digest email via Django 6.1 `MAILERS["default"]` (`EmailMessage(...).send(using="default")`) when `email_reminders_enabled=True`, then marks `sent_at=now`. `config/settings/base.py` (`_build_default_mailer`) supports both `console.EmailBackend` (offline default) and `smtp.EmailBackend` (Brevo relay host/port/TLS/auth via `.env`).

### 5. In-App Notifications Inbox, Live Header Badge & Scheduler Docs
- Mounted `/notifications/`, `/notifications/<pk>/read/`, and `/notifications/mark-all-read/` (`notifications/urls.py`, `notifications/views.py`, `config/urls.py`), strictly scoped to `request.user` (`404` across users).
- Exposed `UNREAD_NOTIFICATIONS_COUNT` safely in `config/context_processors.py`, rendered an `Alerts` link in `templates/base.html` and Dashboard, and wired live `hx-swap-oob="outerHTML"` updates for both `#nav-unread-badge` and `#header-alerts-label`.
- Documented local 15-minute cron / Windows Task Scheduler setup and hosted cron options in [docs/SCHEDULER.md](../SCHEDULER.md).

### 6. Automated Tests (`tests/test_notifications.py`)
- `test_cadence_and_quiet_hours_pure_helpers`
- `test_question_etiquette_caps_cooldowns_and_skip_checkin`
- `test_scheduler_idempotent_checkin_regret_renewal_and_console_email`
- `test_quiet_hours_defers_notifications_and_settings_disables_email`
- `test_scheduled_memory_and_gmail_respect_flags_and_cooldowns`
- `test_dry_run_command_inbox_mark_read_and_cross_user_isolation`
- `test_django_mailer_builds_console_and_brevo_smtp_backends`

## Verification Results
- `.\venv\Scripts\pre-commit.exe run --all-files`, `.\venv\Scripts\ruff.exe check .`, `.\venv\Scripts\ruff.exe format --check .`, `manage.py check`, `makemigrations --check --dry-run` -> clean (`117 files`).
- `.\venv\Scripts\python.exe manage.py run_scheduled_jobs --dry-run` -> clean exit (`0`).
- `.\venv\Scripts\pytest.exe` -> **79 passed** (`AI_ENABLED=False` and `GMAIL_ENABLED=False` offline defaults verified).
- `.\venv\Scripts\pip-audit.exe` -> `No known vulnerabilities found`.
- Browser QA on Chrome across `/notifications/` (`360x800`, `768x900`, `1280x850` + live HTMX `Mark read`), `/` Dashboard (`360x800`, `1280x850`), and `/settings/` (`1280x850`) -> zero JS/console errors, all requests HTTP `200`, and zero clipping or horizontal overflow.

## Still Open (Phase 8+)
- **User Decision (Optional Live Brevo SMTP):** Fill `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, and verified `DEFAULT_FROM_EMAIL` in `.env` (or keep `console` backend locally) and configure your preferred 15-minute `run_scheduled_jobs` trigger.
- **Phase 8:** Monthly report generation (`reports/`), final month-end user check-in/review inputs, renewal decisions, Chart.js charts, print stylesheet, and CSV export.
