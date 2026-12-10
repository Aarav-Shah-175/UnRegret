# UnRegret Production Deployment Guide

UnRegret runs as a single Django 6.1 application backed by PostgreSQL (`DATABASE_URL`), WhiteNoise static asset serving (`CompressedManifestStaticFilesStorage`), Gunicorn (`Procfile`), optional Brevo SMTP email delivery, and an idempotent 15-minute scheduler command (`python manage.py run_scheduled_jobs`).

> **Zero external dependencies required to start:** The entire app (ledger, promises, worth-it check-ins, regret windows, reports, CSV/JSON export, and template alerts) works cleanly with `AI_ENABLED=false` and `GMAIL_ENABLED=false`.

---

## 1. Required & Optional Environment Variables

Set these variables in your host's environment/secrets panel (never commit `.env` or real secrets):

| Variable | Required in Prod | Description / Example |
| --- | --- | --- |
| `DJANGO_SETTINGS_MODULE` | Yes | `config.settings.prod` (`config/wsgi.py` also defaults to `config.settings.prod`) |
| `PYTHON_VERSION` | Render | `3.12.10` (matches `.python-version`) |
| `SECRET_KEY` | Yes | Long random string (`python -c "import secrets; print(secrets.token_urlsafe(50))"`) |
| `ALLOWED_HOSTS` | Yes | `.onrender.com` (or your custom host; `*.onrender.com` is normalized cleanly and `RENDER_EXTERNAL_HOSTNAME` is auto-added) |
| `CSRF_TRUSTED_ORIGINS` | Yes (HTTPS) | `https://*.onrender.com` (or exact `https://<your-app>.onrender.com`) |
| `SECURE_SSL_REDIRECT` | Prod (`true`) | Redirect HTTP to HTTPS (`true`; `SECURE_PROXY_SSL_HEADER` is preconfigured) |
| `DATABASE_URL` | Prod Postgres | External Postgres URL from **Neon** or **Supabase**, e.g. `postgresql://user:pass@host/dbname?sslmode=require` |
| `DATABASE_SSL_REQUIRE` | Prod Postgres | Defaults to `true` whenever `DATABASE_URL` uses PostgreSQL (enforces `sslmode=require`) |
| `DB_CONN_MAX_AGE` | Optional | Defaults to `600` (set `0` if using Supabase/PgBouncer transaction pooler on port `6543`) |
| `AI_ENABLED` | Optional | `false` (deterministic rule fallbacks) or `true` (enables Groq phrasing/extraction) |
| `GROQ_API_KEY` | If `AI_ENABLED=true` | Groq API key from console.groq.com |
| `GROQ_MODEL_FAST` | If `AI_ENABLED=true` | Fast model ID, e.g. `openai/gpt-oss-20b` or `llama-3.1-8b-instant` |
| `GROQ_MODEL_QUALITY` | If `AI_ENABLED=true` | Quality model ID, e.g. `openai/gpt-oss-120b` or `llama-3.3-70b-versatile` |
| `GMAIL_ENABLED` | Optional | `false` (manual/paste only) or `true` (enables optional `gmail.readonly` connect) |
| `GOOGLE_CLIENT_ID` | For Google OAuth | Web application OAuth Client ID from Google Cloud Console |
| `GOOGLE_CLIENT_SECRET` | For Google OAuth | Web application OAuth Client Secret |
| `FERNET_KEY` | If `GMAIL_ENABLED=true` | Generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `EMAIL_BACKEND` | Optional | `notifications.email_backends.BrevoApiEmailBackend` on Render Free (blocks SMTP ports `25/465/587`), or `django.core.mail.backends.smtp.EmailBackend` when SMTP is allowed |
| `BREVO_API_KEY` | Recommended (Render) | Brevo Transactional API v3 key (`xkeysib-...`); sends over HTTPS `https://api.brevo.com/v3/smtp/email` (`prod.py` also auto-selects `BrevoApiEmailBackend` if `EMAIL_BACKEND` is unset and `BREVO_API_KEY` is provided) |
| `EMAIL_HOST` | With SMTP only | `smtp-relay.brevo.com` |
| `EMAIL_PORT` | With SMTP only | `587` |
| `EMAIL_USE_TLS` | With SMTP only | `true` |
| `EMAIL_HOST_USER` | With SMTP only | Your Brevo SMTP login |
| `EMAIL_HOST_PASSWORD` | With SMTP only | Your Brevo SMTP key |
| `DEFAULT_FROM_EMAIL` | With email | Verified Brevo sender email, e.g. `UnRegret <noreply@yourdomain.com>` |
| `SCHEDULER_TOKEN` | Optional cron URL | Secret string enabling `POST /notifications/cron/`; leave blank to keep route disabled (`404`) |

---

## 2. Database, Static Files & WSGI

- **Migrations:** Run `python manage.py migrate --noinput`. On hosts supporting `Procfile` release phases, `Procfile` executes `migrate` + `collectstatic` automatically on every deploy.
- **Static files (WhiteNoise):** `config/settings/base.py` configures `WhiteNoiseMiddleware` and `CompressedManifestStaticFilesStorage`, serving self-hosted fonts, CSS tokens (`#FBF6EE` / `#0F5257`), vendored icons, HTMX, and Chart.js directly from Django (`STATIC_ROOT = BASE_DIR / "staticfiles"`). Run `python manage.py collectstatic --noinput` at build or release time.
- **WSGI server:** `Procfile` starts Gunicorn cleanly on `$PORT`:
  `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60`
- **Healthcheck path:** Point host readiness/health checks to `/health/` (`200 OK`).

---

## 3. Live HTTPS Google OAuth Redirect URIs

Once your host gives you a live HTTPS domain (for example `https://unregret-pilot.onrender.com`):
1. Open **Google Cloud Console -> APIs & Services -> Credentials** -> select your Web application OAuth Client.
2. Under **Authorized JavaScript origins**, add `https://<your-domain>`.
3. Under **Authorized redirect URIs**, add BOTH callback URLs:
   - Google Sign-In (`django-allauth`):
     `https://<your-domain>/accounts/google/login/callback/`
   - Optional Read-Only Gmail Sync (`gmail_sync`):
     `https://<your-domain>/gmail/callback/`
4. Keep your local `http://127.0.0.1:8000/...` URIs during development, or split dev vs. prod into separate OAuth clients.
5. In **Google Auth platform -> Audience**, keep status in **Testing** for a private pilot (up to 100 listed test users; tokens refresh every 7 days — see [`docs/PILOT_CHECKLIST.md`](PILOT_CHECKLIST.md)).

---

## 4. Choosing a Free Hosting Option

Pick one host below (never commit secrets into Git):

### Option A: Render Free Web Service + External PostgreSQL (Neon or Supabase)
1. Push your repository branch (`main`) to GitHub. A ready-to-use [`render.yaml`](../render.yaml) Blueprint is included alongside `build.sh` and `Procfile`.
2. Create a free PostgreSQL database on **Supabase** (or Neon) and copy its connection string into `DATABASE_URL` (SSL `sslmode=require` is applied automatically for PostgreSQL in `config/settings/base.py`). On **Supabase**, choose **Connect -> Connection String -> Type: URI -> Method: Session pooler (`port 5432`)**, because Render Free only supports IPv4 outbound networking (Direct connection is IPv6-only, while Transaction pooler port `6543` conflicts with `psycopg3` prepared statements).
3. Create a **Web Service** (or Blueprint sync via `render.yaml`) on Render connected to your GitHub repo:
   - **Runtime:** Python (`3.12.10` via `.python-version` and `PYTHON_VERSION=3.12.10`)
   - **Build Command:** `./build.sh` *(installs `requirements.txt`, collects WhiteNoise static assets, runs `migrate --noinput`, creates `unregret_cache` via `createcachetable`, and seeds demo data when `DEMO_LOGIN_ENABLED=true`)*
   - **Start Command:** `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 60` *(single worker + 4 threads fits Render Free's 512 MB RAM budget cleanly)*
   - **Health Check Path:** `/health/` *(executes `SELECT 1` DB check and is exempt from `SECURE_SSL_REDIRECT`)*
4. Add the environment variables from Section 1 (`DJANGO_SETTINGS_MODULE=config.settings.prod`, `SECRET_KEY`, `DATABASE_URL`, `ALLOWED_HOSTS=unregret.onrender.com,.onrender.com`, `CSRF_TRUSTED_ORIGINS=https://unregret.onrender.com,https://*.onrender.com`, `TRUST_PROXY_IP_HEADERS=true`, `BREVO_API_KEY=...`, `EMAIL_BACKEND=notifications.email_backends.BrevoApiEmailBackend`, `DEFAULT_FROM_EMAIL`, Google OAuth keys, Groq keys, `FERNET_KEY`). For a live demo account alongside Google Sign-In, also set `DEMO_LOGIN_ENABLED=true` and a strong `DEMO_LOGIN_PASSWORD` (keep `DEMO_LOGIN_ENABLED=false` otherwise). Note: Render Free blocks outbound SMTP ports (`25`, `465`, `587`), so `BrevoApiEmailBackend` uses HTTPS (`https://api.brevo.com/v3/smtp/email`) on port `443`.
5. **15-minute scheduler on Render Free:** Render Free web services sleep when idle and do not include free native cron jobs. Set `SCHEDULER_TOKEN` in Render env vars, then add a free monitor on **cron-job.org** (or GitHub Actions `schedule`) every 15 minutes sending:
   - Method: `POST`
   - URL: `https://<app>.onrender.com/notifications/cron/`
   - Header: `X-Scheduler-Token: <your-SCHEDULER_TOKEN>`

### Option B: PythonAnywhere (Beginner-Friendly Free Tier)
1. Upload/clone the repository into `/home/<username>/UnRegret` and create a Python `3.12` virtualenv (`pip install -r requirements.txt`).
2. Configure environment variables in your virtualenv `postactivate` / WSGI file (`DJANGO_SETTINGS_MODULE=config.settings.prod`, `SECRET_KEY`, `ALLOWED_HOSTS=<username>.pythonanywhere.com`, `CSRF_TRUSTED_ORIGINS=https://<username>.pythonanywhere.com`).
3. Run `python manage.py migrate --noinput` and `python manage.py collectstatic --noinput`, then map `/static/` in the **Web -> Static files** panel to `/home/<username>/UnRegret/staticfiles`.
4. Point the PythonAnywhere WSGI file to `config.wsgi.application`.
5. Free accounts include a daily native scheduled task for `python manage.py run_scheduled_jobs` (upgrade or combine with `POST /notifications/cron/` + `SCHEDULER_TOKEN` if you want 15-minute quiet-hours / check-in granularity).

### Option C: Fly.io (`fly launch` + Postgres / Litefs Volume)
1. Install `flyctl` and run `fly launch --no-deploy` in the project directory (`.python-version` and `Procfile` are detected automatically).
2. Attach Postgres (or mount a persistent volume) and set secrets via `fly secrets set SECRET_KEY=... DJANGO_SETTINGS_MODULE=config.settings.prod ALLOWED_HOSTS=<app>.fly.dev CSRF_TRUSTED_ORIGINS=https://<app>.fly.dev ...`.
3. Set `fly deploy`.
4. Run `python manage.py run_scheduled_jobs` every 15 minutes via a small scheduled machine (`fly machine run` / `--schedule`) or via `POST /notifications/cron/` with `SCHEDULER_TOKEN`.

---

## 5. Pre-Launch Verification Commands

Run these locally against `config.settings.prod` (with test env vars) before pushing:
```powershell
.\venv\Scripts\python.exe manage.py check --deploy --settings=config.settings.prod
.\venv\Scripts\pytest.exe
.\venv\Scripts\ruff.exe check .
.\venv\Scripts\pip-audit.exe
```
