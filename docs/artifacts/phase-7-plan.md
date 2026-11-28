# Phase 7 Implementation Plan: Scheduler, Question Etiquette & Calm Reminders

**Branch:** `phase/7-notifications`
**Source of Truth:** `docs/MASTER_PROMPT.md` (Sections 2, 4.4, 6, 7 Phase 7, 8, 9) & `AGENTS.md`

## Objective
Implement calm, idempotent background scheduling (`python manage.py run_scheduled_jobs`), strict question etiquette (`PromptLog` caps, skip cooldowns, `ask_less`, no consecutive repeats), quiet-hours enforcement, in-app notification inbox & badge, and optional reminder emails using Django 6.1 `MAILERS` (defaulting to the console email backend until a free provider is chosen at Gate 7). Everything continues working cleanly with `AI_ENABLED=false` and `GMAIL_ENABLED=false`.

## Planned Changes

### 1. User Profile Scheduler & Email Preferences (`accounts/`)
- Add `email_reminders_enabled` (`BooleanField(default=True)`) and `next_reminder_at` (`DateTimeField(null=True, blank=True)`) to `accounts.models.UserProfile` (`accounts/migrations/0002_...`) and update `docs/SCHEMA.md`.
- Expose `email_reminders_enabled` in `UserSettingsForm`, `update_profile_settings()`, and `templates/accounts/settings.html` so users can switch between email + in-app reminders vs strictly in-app reminders.

### 2. Pure Cadence & Quiet-Hours Rules (`notifications/cadence.py`)
- `interval_days_for_profile(frequency, custom_days=None, *, ask_less=False) -> int` mapping `daily` (`1`), `every_2_days` (`2`), `every_5_days` (`5`), `weekly` (`7`), `custom` (`1..30`), doubled cleanly (`min 2` days) when `ask_less=True`.
- `is_within_quiet_hours(local_time, quiet_start, quiet_end) -> bool` supporting overnight spans (e.g. `22:00–08:00`) and daytime quiet windows.
- `extract_commitment_id_from_question_key(question_key)` helper.

### 3. Question Etiquette & Skippable Check-ins (`ledger/` + `notifications/`)
- Add `"skip"` (`"Skip for now"`) to `CheckinForm`, `record_usage_checkin`, and `templates/ledger/partials/checkin_widget.html` alongside one-line explanation copy (`"1-tap check-in to compare promise vs actual — skippable anytime."`).
- Implement `choose_etiquette_checkin_candidate()` so Dashboard check-in prompts obey:
  - Daily cap (`2` per local day default, `1` when `ask_less=True`).
  - Skipped-item cooldown (`max(interval_days, 2)` days, doubled if `ask_less`).
  - Never repeat the exact same commitment prompt twice in a row when another candidate is available.

### 4. Idempotent Scheduler & Console Email Dispatch (`notifications/services.py` + `notifications/management/commands/run_scheduled_jobs.py`)
- Implement `run_scheduled_jobs(now=None, user_id=None, dry_run=False, skip_gmail=False, skip_memory=False)` executing per active user:
  1. **Check-in prompt reminders (`Notification.Kind.CHECKIN`)** aligned to user cadence, `next_reminder_at`, and etiquette rules; sets idempotency key `checkin:<user_id>:<day>:<commitment_id>`.
  2. **Regret-window alerts (`Notification.Kind.REGRET_WINDOW`)** via `engine.evaluate_regret_window` at `30`, `14`, `7`, and `1` day marks (`regret:<user_id>:<item_id>:cp<checkpoint>:<deadline>`).
  3. **Renewal reminders (`Notification.Kind.RENEWAL`)** for recurring items due within `7` days with `engine.recommend_renewal_action` guidance (`renewal:<user_id>:<item_id>:<due_date>`).
  4. **Scheduled Gmail sync** (only when `GMAIL_ENABLED=True`, `profile.can_connect_gmail`, connected, and cooldown elapsed); queues `GMAIL_RECONNECT` if grant expired.
  5. **Scheduled memory summarization** (when new notes/usage outdate rolling summary or cooldown elapsed, calling `ai.memory.refresh_user_memory_summary` with `AI_ENABLED=false` template fallback intact).
  6. **Quiet-hours-safe delivery & digest email**: leaves `Notification.sent_at=None` during quiet hours; outside quiet hours, batches due unsent notifications into one calm email via Django 6.1 `EmailMessage(...).send(using="default")` (console backend by default) when `email_reminders_enabled` is enabled, then marks `sent_at=now`.
- Management command `python manage.py run_scheduled_jobs` (`--now`, `--user-id`, `--dry-run`, `--skip-gmail`, `--skip-memory`), idempotent if run every 15 minutes and structured-logged without message/PII content.

### 5. In-App Notifications Inbox, Dashboard Card & Docs (`notifications/`, `templates/`, `config/`)
- Routes mounted at `/notifications/` (`inbox`, `<pk>/read/`, `mark-all-read/`), strictly scoped to `request.user` (`404` across users).
- Expose safe `unread_notifications_count` in `config/context_processors.py` cleanly for authenticated users and show header badge + Dashboard summary link.
- Document local + hosted cron setup (`15`-minute schedule) in `docs/SCHEDULER.md`.

### 6. Automated & Browser Verification
- Unit and integration tests in `tests/test_notifications.py` (cadence, overnight quiet hours, daily etiquette caps & skip cooldowns, scheduler idempotency across 15-min runs, quiet-hours deferral -> `mail.outbox` delivery, offline `AI_ENABLED=false`/`GMAIL_ENABLED=false` compatibility, inbox UI + cross-user `404` isolation).
- `pre-commit run --all-files`, `ruff check .`, `ruff format --check .`, `manage.py check`, `makemigrations --check --dry-run`, `pytest`, `pip-audit`, and Chrome screenshots across `360px`, `768px`, and `1280px`.
