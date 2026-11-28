# UnRegret Scheduler Guide

UnRegret uses a single idempotent Django management command (`run_scheduled_jobs`) intended to run every **15 minutes** instead of heavier background workers (no Celery or Redis needed).

## What `run_scheduled_jobs` Does
Each run scans active users cleanly, logs counts only (never message or PII content), and safely skips already-sent items using unique `idempotency_key` records:
1. **Check-in reminders:** Triggers according to the user's configured check-in cadence (`Daily`, `Every 2 days`, `Every 5 days`, `Weekly`, or `Custom`) and respects `Ask me less`, daily prompt caps, skip cooldowns, and quiet hours.
2. **Regret-window alerts:** Checks `30`, `14`, `7`, and `1` day checkpoints before any `cancel_deadline`.
3. **Renewal reminders:** Flags recurring items due within `7` days with deterministic `Renew / Downgrade / Pause / Cancel` suggestions.
4. **Optional read-only Gmail sync:** Runs only when `GMAIL_ENABLED=true`, `18+` is confirmed, Gmail is connected, and the per-user sync cooldown (`6h`, or `24h` with Ask-less) has elapsed; creates a calm `Reconnect Gmail` alert if permission expired.
5. **Memory summarization:** Updates a user's rolling summary (`ai.memory.refresh_user_memory_summary`) when history changes after cooldown (works via rules templates when `AI_ENABLED=false`).
6. **Quiet-hours email dispatch:** Holds due notifications (`sent_at=None`) during quiet hours; outside quiet hours, sends one calm plain-text digest email via `MAILERS["default"]` (`console` backend by default) when `email_reminders_enabled` is turned on.

## Running Locally
Run once on demand from `D:\UnRegret`:
```powershell
.\venv\Scripts\python.exe manage.py run_scheduled_jobs
```

Helpful flags:
- `--dry-run`: evaluates jobs and rolls back DB changes without sending emails.
- `--now 2026-12-01T14:00:00+05:30`: simulates a specific local timestamp.
- `--user-id <id>`, `--skip-gmail`, `--skip-memory`: scopes or narrows a run.

### Option A: Windows Task Scheduler (Every 15 Minutes)
1. Open **Task Scheduler** -> **Create Basic Task** -> name it `UnRegret Scheduler`.
2. Set trigger to **Daily**, then open Properties -> **Triggers -> Edit -> Repeat task every `15 minutes` indefinitely**.
3. Action: **Start a program**:
   - Program/script: `D:\UnRegret\venv\Scripts\python.exe`
   - Arguments: `manage.py run_scheduled_jobs`
   - Start in: `D:\UnRegret`

### Option B: Linux / macOS Cron
Add to `crontab -e`:
```cron
*/15 * * * * cd /path/to/UnRegret && /path/to/UnRegret/venv/bin/python manage.py run_scheduled_jobs >> /var/log/unregret-scheduler.log 2>&1
```

## Running on a Free Host (Phase 10 Options)
When deploying on a free/low-cost host, trigger the exact same command every 15 minutes using your host's native scheduler (or Phase 10 webhook + cron-job.org if your tier sleeps without native cron):
- **PythonAnywhere:** Scheduled Tasks tab (daily/hourly native runner; or frequent runner on paid/cron-job trigger).
- **Render / Railway / Fly.io:** Native Cron Job service running `python manage.py run_scheduled_jobs` on schedule `*/15 * * * *`.
- **GitHub Actions `schedule` or cron-job.org** (covered in Phase 10 `DEPLOY.md` once you choose your host).
