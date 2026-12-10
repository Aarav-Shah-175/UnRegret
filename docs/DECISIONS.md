# Architectural Decisions

## ADR-001: Python 3.12 Virtual Environment via `py -3.12`
- **Context:** The host machine has Python 3.10 on default `PATH` and Python `3.12.10` via the Windows `py` launcher.
- **Decision:** Create `venv/` explicitly with `py -3.12 -m venv venv` and target `py312` in `pyproject.toml` and CI.
- **Why:** Satisfies Python 3.12+ and Django 6.1 compatibility without altering global `PATH`.

## ADR-002: Split Settings (`config.settings.{base,dev,prod}`)
- **Context:** Local dev, CI tests, and production have different security and storage requirements.
- **Decision:** Keep shared defaults and feature flags in `base.py`, SQLite/console email/dev-only key fallback in `dev.py`, and strict env requirements + HTTPS/cookie hardening in `prod.py`. `manage.py` and `pytest` default to `config.settings.dev`; `wsgi.py`/`asgi.py` default to `config.settings.prod`.
- **Why:** Prevents accidental `DEBUG=True` or missing HTTPS settings in production while letting tests and dev run cleanly out of the box.

## ADR-003: Pure-Python `engine/` Outside `INSTALLED_APPS`
- **Context:** Worthiness, optimism multiplier, allocation ratios, and renewal rules must be deterministic and fast to test.
- **Decision:** Keep `engine/` as a standalone Python package with zero `django` imports, enforced via AST test (`tests/test_engine_boundary.py`).
- **Why:** Ensures numbers always come from testable code with no framework coupling.

## ADR-004: Explicit Token File Patterns in `.gitignore`
- **Context:** `.gitignore` must block OAuth/Gmail token files while preserving Phase 1's `tokens.css`.
- **Decision:** Ignore specific patterns (`token.json`, `token.pickle`, `tokens.json`, `*.token`, `*oauth*token*`, `client_secret*.json`, `credentials*.json`) rather than a wildcard `*token*`.
- **Why:** Protects credentials without hiding design-system CSS files.

## ADR-005: Phased Pinned Dependencies (>= 2 Weeks Old)
- **Context:** Master prompt prefers stable package releases at least two weeks old and clean `pip-audit`.
- **Decision:** Pin runtime packages needed now (`Django==6.1.3`, `django-environ==0.14.0`, `dj-database-url==3.1.2`, `whitenoise==6.12.0`, `gunicorn==27.0.1`, `psycopg[binary]==3.3.9`, `cryptography==50.0.2`, `pydantic==2.14.3`) plus dev tools (`pytest==9.2.0`, `pytest-django==4.14.0`, `ruff==0.17.5`, `pre-commit==4.7.0`, `pip-audit==2.10.1`), all released on or before `2026-11-12`. Phase-specific SDKs (`django-allauth`, `groq`, Google APIs) will be added and audited in Phases 2, 5, and 6.
- **Why:** Keeps Phase 0 lean and auditable while honoring the 2-week release age rule.

## ADR-006: WCAG AA Semantic Tint & Ink Tokens Alongside Flat Palette
- **Context:** Direct small body text on `#F0735A` coral (3.96:1 with `#3B3A36`) or `#6BAE8A` green (4.36:1 with `#3B3A36`) falls below WCAG AA's 4.5:1 threshold for normal text.
- **Decision:** Keep the exact flat brand tokens (`--color-coral: #F0735A`, `--color-green: #6BAE8A`) for borders, progress/ratio segments, and chart bars, while pairing text badges and alert cards with accessible surface tints (`#FCE7E2`, `#E4F1E9`) and darker semantic inks (`#A63B24` at 5.96:1, `#1E5B3E` at 7.45:1) plus icons so status never relies on color alone.
- **Why:** Preserves the exact brand palette while guaranteeing WCAG AA readability.

## ADR-007: Self-Hosted Frontend Assets & CSP-Safe External JS
- **Context:** No external CDNs and strict CSP (no inline scripts) are required.
- **Decision:** Vendor `DM Sans` (`@fontsource/dm-sans@5.3.0`), `htmx.org@2.0.11`, `chart.js@4.6.1`, and `lucide-static@1.73.0` SVG paths directly into `static/` and `templates/partials/icon.html`. Pass dynamic chart payloads via Django's `json_script` and run all UI behavior from deferred external scripts (`app.js`, `charts.js`).
- **Why:** Eliminates third-party CDN dependencies, satisfies strict CSP, and prevents layout/FOUT issues offline.


## ADR-008: `django-allauth` 65.x Basic Scopes & Dual Guard on Dev Login
- **Context:** Google Sign-In needs `openid`, `email`, and `profile` only (separate from optional Phase 6 `gmail.readonly`), while local development must stay unblocked before OAuth keys exist.
- **Decision:** Configure `django-allauth[socialaccount]==65.22.1` using modern 65.x `ACCOUNT_LOGIN_METHODS`/`ACCOUNT_SIGNUP_FIELDS` settings, populate Google `APP` credentials only when both env vars are present, and guard `/accounts/dev-login/` both at URL registration and inside `dev_login_view` with `settings.DEBUG`.
- **Why:** Prevents accidental exposure of passwordless dev login even if settings are dynamically overridden, and guarantees Gmail permissions are never requested at sign-in.

## ADR-009: Deterministic INR/Western Currency Formatting in Python
- **Context:** OS-level `locale.setlocale` varies across Windows and Linux containers and is not thread-safe.
- **Decision:** Implement deterministic Indian lakh/crore (`₹1,23,456`) and standard comma grouping in `accounts.services.format_money`.
- **Why:** Produces consistent INR and multi-currency display across local dev, CI, and production servers.

## ADR-010: Trailing 30-Day Usage Window & HTMX Out-of-Band Ledger Updates
- **Context:** Monthly goals apply on a rolling 30-day cadence, while resetting counts abruptly on the 1st of a calendar month would hide recent usage; clicking a check-in button also changes cost per use, regret-window details, and recent check-in logs elsewhere on the same screen.
- **Decision:** Count trailing 30-day `UsageEvent` records for recurring commitments (and all-time records for `one_time` items) inside `ledger.services.get_actual_uses_by_commitment`, and return HTMX `hx-swap-oob="outerHTML"` partials from `commitment_checkin_view` when handling `HX-Request`.
- **Why:** Keeps promise-vs-reality ratios smooth across month boundaries and updates all dependent metrics atomically without a full page reload.

## ADR-011: Runtime `DEBUG` Enforcement on `dev_login_view`
- **Context:** Mounting `/accounts/dev-login/` conditionally at URL-import time prevented Django `@override_settings(DEBUG=True)` tests from reaching the route whenever `.env` set `DEBUG=False`.
- **Decision:** Register `/accounts/dev-login/` in `accounts/urls.py` and check `if not settings.DEBUG: raise Http404("Not found")` inside `dev_login_view` before checking the HTTP method.
- **Why:** Keeps `dev_login` strictly 404 (on both GET and POST) whenever `DEBUG=False` in production or local `.env`, while allowing test suites to toggle `DEBUG` deterministically.

## ADR-012: Reusing `PreferenceWeight` & Current-Month `MonthlyReview` for Ratings
- **Context:** Worth scores need optional `"was it worth it?"` (`1..5`) ratings and allocation needs per-item `1..5` preference weights without forcing extra migrations on Phase 2's frozen schema.
- **Decision:** Persist preference slider weights via `accounts.PreferenceWeight` and persist `"was it worth it?"` taps via current-month `reports.MonthlyReview(user_rating=...)`, computing cost-per-use baselines from the user's other active/prior category usage events or labeled generic currency defaults.
- **Why:** Reuses normalized Phase 2 tables cleanly while ensuring zero-history items carry explicit generic-baseline labeling.

## ADR-013: Rules-First Extraction & Model-Capability-Aware Groq Mode
- **Context:** Groq's free tier enforces strict per-model RPM/TPM caps, and only select Groq models (`openai/gpt-oss-*`, `llama-4-scout/maverick`, `kimi-k2-instruct`) support strict constrained `json_schema`, whereas `llama-3.1-8b-instant` and `llama-3.3-70b-versatile` use `json_object` mode.
- **Decision:** Run redacted regex/template extraction first in `ai/rules_parser.py` (skipping Groq whenever confidence `>= 0.85`), enforce a single `ai/gateway.py` SDK boundary, switch automatically between `json_schema` and `json_object` based on `GROQ_MODEL_FAST`/`GROQ_MODEL_QUALITY`, retry Pydantic validation once, verify every phrased number with `ai/number_checker.py`, and fall back deterministically whenever `AI_ENABLED=false`, rate limits hit, or numbers mismatch.
- **Why:** Protects free-tier quotas, prevents hallucinated amounts/counts from reaching users, and guarantees 100% offline/fallback reliability.

## ADR-014: Phone Redaction Prioritized Ahead of Card/Account Digits
- **Context:** International phone numbers like `+91 9876543210` contain 12 digits, which caused the 12–19 digit card/account matcher to match first and leave a stray `+` (`+[ACCOUNT_REDACTED]`).
- **Decision:** Apply phone regex matching before 12–19 digit card/account matching in `ai/redaction.py`, and handle explicit `"card ending in NNNN"` / `"A/C No. XXNNNN"` labels cleanly.
- **Why:** Strips international phones completely into `[PHONE_REDACTED]` without leaving partial punctuation.

## ADR-015: Reasoning-Model Token Budget (`max_completion_tokens` & `reasoning_effort="low"`)
- **Context:** Reasoning models such as `openai/gpt-oss-20b` and `openai/gpt-oss-120b` share `max_tokens`/`max_completion_tokens` between hidden chain-of-thought reasoning and final JSON output; small output caps (`240–320` tokens) exhaust before emitting JSON, triggering Groq `json_validate_failed`.
- **Decision:** Detect reasoning models (`is_reasoning_model`), pass `max_completion_tokens >= 2048` and `reasoning_effort="low"`, and reserve `>= 1600` quota tokens before reconciling against actual `usage.total_tokens`, while keeping compact `max_tokens` for non-reasoning Llama models.
- **Why:** Guarantees structured JSON completion fits within budget while preserving tight token estimates for non-reasoning models.

## ADR-016: Fernet-Encrypted Gmail Tokens, PKCE `code_verifier` Session Binding & Transient Body Discard
- **Context:** Phase 6 adds optional incremental read-only Gmail sync (`gmail.readonly`) using `google-auth-oauthlib==1.5.0` and `google-auth==2.62.2` (skipping <2-week-old `google-auth==2.63.1`). `Flow.authorization_url` auto-generates a PKCE `code_verifier` that `Flow.fetch_token` expects back on callback.
- **Decision:** Validate `FERNET_KEY` upfront and encrypt stored refresh tokens in `GmailConnection.encrypted_refresh_token` (`gmail_sync/crypto.py`) without plaintext fallback; store both OAuth `state` and PKCE `code_verifier` in the user session across `/gmail/start/` -> `/gmail/callback/`; pass `scopes=None` during callback token exchange (`complete_gmail_oauth`) so `oauthlib` accepts incremental unions of sign-in scopes (`openid`, `userinfo.email`, `userinfo.profile`) + `gmail.readonly` without failing on `Scope has changed`, then explicitly verify `GMAIL_READONLY_SCOPE` is present in `creds.granted_scopes`/`creds.scopes`; parse MIME parts (`text/plain` with HTML-stripped fallback) in memory and pass extracted facts through `ai.gateway.extract_bill()` before discarding raw bodies completely (storing at most `sender_domain`, `source_message_id`, and `<=200`-char redacted `evidence_snippet`).
- **Why:** Prevents PKCE `invalid_grant` errors on callback, protects Gmail refresh tokens at rest, and upholds Google Limited Use and strict data minimization.

## ADR-017: Django 6.1 `MAILERS` Email Dispatch & Quiet-Hours Deferral
- **Context:** Config uses Django 6.1's `MAILERS["default"]` (`console` backend by default); accessing `settings.EMAIL_BACKEND` raises `AttributeError` when `MAILERS` is configured, `console.EmailBackend` raises `InvalidMailer` if SMTP `OPTIONS` (`host`, `port`) are passed to it, and background cron runs every 15 minutes regardless of user sleep hours.
- **Decision:** Build `MAILERS["default"]` via `_build_default_mailer()` in `config/settings/base.py` so `OPTIONS` (`host`, `port`, `username`, `password`, `use_tls`/`use_ssl`, `timeout` for Brevo SMTP) are attached strictly when `EMAIL_BACKEND` is `smtp.EmailBackend`; dispatch calm digest reminder emails via `EmailMessage(...).send(using="default")`; create alerts with unique `idempotency_key`s and `sent_at=None` if due during `[quiet_hours_start, quiet_hours_end)` and hold delivery until outside quiet hours (or skip external emails immediately when `UserProfile.email_reminders_enabled=False`).
- **Why:** Supports seamless switching between local `console` output and Brevo free SMTP via `.env` without Django 6.1 `InvalidMailer` errors, prevents noisy late-night emails, and batches multi-item updates calmly.

## ADR-018: Acyclic Question Etiquette Module (`notifications/cadence.py` & `notifications/etiquette.py`)
- **Context:** Both `ledger.services.summarize_user_dashboard` and `notifications.services.run_scheduled_jobs` must enforce `PromptLog` daily caps (`2/day`, or `1/day` with `ask_less`), skip cooldowns, and no-repeat selection without creating circular imports with `ledger`.
- **Decision:** Isolate pure time/interval math into `notifications/cadence.py` and DB `PromptLog` filtering into `notifications/etiquette.py` operating strictly on candidate IDs (importing only `accounts` and `notifications.models`).
- **Why:** Guarantees identical etiquette behavior in interactive Dashboard sessions and background 15-minute scheduler runs with zero circular imports.

## ADR-019: Calendar-Month Report Scoping, Formula-Safe CSV & Dynamic Chart Labels
- **Context:** Monthly reports must reflect actual `UsageEvent` counts within the requested calendar month (`?month=YYYY-MM`), persist month-end overrides (`MonthlyReview`), render multi-currency Chart.js bars without inline JS, and protect exported CSV files from spreadsheet formula execution.
- **Decision:** Sum `UsageEvent` counts inside `[month_start, month_end]` while letting explicitly saved `MonthlyReview` verdicts preserve month-end stepper adjustments; reuse `engine/` helpers (`compute_worth_score`, `recommend_renewal_action`, `compute_budget_allocation`) and `ai.gateway.phrase_note()` cleanly; prefix exported CSV strings starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with `'`; pass `datasetLabel` dynamically via `json_script:"report-chart-data"` into `static/js/charts.js`; and schedule `Notification.Kind.MONTHLY_REPORT` alerts near month-end only when prior commitment or usage history exists for `target_month_end`.
- **Why:** Prevents future/prior month counts from skewing a calendar month's verdict, keeps spreadsheets safe against CSV injection, avoids currency hardcoding in Chart.js, and prevents empty-history month-end alerts for new signups.

## ADR-020: Strict Django 6.1 CSP (`script-src 'self'`), `REMOTE_ADDR` Rate Limiting & Token-Safe Export
- **Context:** Production hardening requires strict Content-Security-Policy with zero inline JavaScript, HTMX/Chart.js compatibility, brute-force/quota protection on auth & AI endpoints, and transparent user data portability.
- **Decision:** Enable Django 6.1's `ContentSecurityPolicyMiddleware` with `SECURE_CSP` enforcing `script-src 'self'` (paired with `htmx-config allowEval:false` and `json_script` data elements), `object-src 'none'`, `frame-ancestors 'none'`, and explicit Google OAuth `form-action`; throttle auth and AI POST endpoints in `RateLimitMiddleware` using direct `REMOTE_ADDR` (avoiding spoofable `X-Forwarded-For` headers); expose plain-language `GET /privacy/` and sanitized `GET /settings/export.json` (never including `encrypted_refresh_token`); and keep `500.html` self-contained without template context dependencies.
- **Why:** Prevents XSS and clickjacking without breaking interactive HTMX/Chart.js/OAuth flows, avoids client IP spoofing bypasses in rate limits, and guarantees fail-safe error rendering and privacy transparency.

## ADR-021: Production `Procfile`, WhiteNoise Chart.js Sourcemap Hygiene & Optional Token-Gated Cron Webhook
- **Context:** Free PaaS tiers (`Render`, `Fly.io`, `PythonAnywhere`) execute `CompressedManifestStaticFilesStorage` (`collectstatic`) against vendored static files and often lack native 15-minute cron scheduling on free plans.
- **Decision:** Add `Procfile` (`release` running `migrate` + `collectstatic --noinput`; `web` launching `gunicorn config.wsgi:application`) and `.python-version` (`3.12.10`); remove the trailing `//# sourceMappingURL=chart.umd.min.js.map` reference in `static/vendor/chart.umd.min.js` where no `.map` file is shipped so WhiteNoise manifest post-processing succeeds strictly; and add optional `POST /notifications/cron/` guarded by non-empty `SCHEDULER_TOKEN` (`404` when blank), `secrets.compare_digest` (`403` on mismatch), `10/min` IP throttling (`429`), and aggregate non-PII `SchedulerRunReport` JSON counts.
- **Why:** Prevents silent deploy-time `MissingFileError` crashes during `collectstatic` and supports 15-minute `run_scheduled_jobs` triggers safely across free hosts without introducing Celery/Redis or exposing cron endpoints when disabled.

## ADR-022: Render Free External Postgres SSL, Host Normalization & Brevo HTTP API Mailer
- **Context:** Render Free Web Services block outbound SMTP ports (`25`, `465`, `587`), expect a build script (`build.sh`) alongside `.python-version` / `Procfile`, inject `RENDER_EXTERNAL_HOSTNAME`, and pair commonly with external PostgreSQL providers (Neon/Supabase) requiring TLS (`sslmode=require`) where SQLite tests must remain unaffected.
- **Decision:** Add `notifications/email_backends.BrevoApiEmailBackend` using stdlib HTTPS `POST https://api.brevo.com/v3/smtp/email` (`api-key` = `BREVO_API_KEY`) and auto-select it in `config/settings/prod.py` whenever `BREVO_API_KEY` is present and `EMAIL_BACKEND` is unset; enforce `OPTIONS["sslmode"] = "require"` automatically in `config/settings/base.py` only when `DATABASE_URL` selects PostgreSQL (`DATABASE_SSL_REQUIRE` override + `DB_CONN_MAX_AGE`); translate `*.onrender.com` env entries cleanly to `.onrender.com` in `ALLOWED_HOSTS` while adding `RENDER_EXTERNAL_HOSTNAME` to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`; and ship `build.sh` with `.gitattributes` enforcing LF line endings.
- **Why:** Enables reliable email digests over port `443` without external HTTP package bloat, prevents accidental `sqlite3` `sslmode` errors locally, and prevents `400`/`403` host and CSRF mismatches on Render.

## ADR-023: Production Google-Only Auth, Shared DatabaseCache & Render Free Blueprint
- **Context:** Hardening `UnRegret` for Render Free (`512 MB` RAM, reverse proxy ingress, no interactive SSH) and Supabase PostgreSQL requires eliminating open Allauth signup/reset endpoints, keeping rate limits and AI token caps consistent behind Render's proxy, ensuring `/health/` validates PostgreSQL without HTTPS redirect loops, bounding list views, and supporting a safely gated demo workspace alongside Google Sign-In.
- **Decision:** Set `SOCIALACCOUNT_ONLY=True` (`404` on `/accounts/signup/` and `/accounts/password/reset/`); extract validated client IPs from Render proxy headers when `TRUST_PROXY_IP_HEADERS=True`; store cache/throttles in PostgreSQL `DatabaseCache` (`unregret_cache`); tune Gunicorn to `--workers 1 --threads 4` in `Procfile` and `render.yaml`; run `SELECT 1` in `/health/` with `SECURE_REDIRECT_EXEMPT=[r"^health/$"]`; paginate `/ledger/`, `/check/`, `/memory/`, and `/notifications/` with `Paginator`; and gate `/accounts/demo-login/` behind both `DEMO_LOGIN_ENABLED=true` and `DEMO_LOGIN_PASSWORD` (`secrets.compare_digest` + lazy `seed_demo`).
- **Why:** Eliminates proxy/multi-worker throttling bypasses, prevents Render Free OOM kills and healthcheck `301` failures, keeps growing histories fast, and protects live demo deployments cleanly.
