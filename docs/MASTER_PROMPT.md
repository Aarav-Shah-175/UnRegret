MASTER PROMPT: Build "UnRegret" (working name), a regret and worthiness tracker
Stack: Django + Groq (free API). Build end to end, in phases, with git.


0. HOW YOU (THE AGENT) MUST WORK
- First, save this entire prompt into the repo as docs/MASTER_PROMPT.md and treat it as the source of truth. Re-read it at the start of every phase.
- Use PLANNING MODE. Before each phase, write an implementation plan artifact (docs/artifacts/phase-N-plan.md). After each phase, write a walkthrough artifact (docs/artifacts/phase-N-walkthrough.md) that says what was built, how to run it, how to test it, and what is still open. Commit both.
- Work in review-driven mode: stop at the end of every phase (a "GATE") and wait for me to say "continue". Never start the next phase on your own.
- Whenever you need something from me (an API key, a console setting, a decision), do not guess and do not invent values. Print a block titled "NEED FROM YOU" with numbered, click-by-click instructions, say exactly which .env variable to fill, and tell me how to confirm it works. Continue with mocks or fakes for anything not yet provided, so I am never blocked.
- Verify your work: run the tests, run the dev server, and use the browser tool to open the pages and take screenshots at 360px, 768px, and 1280px widths. Fix visible problems before showing me.
- Do not rely on memory for library APIs. Check the current documentation for Django, django-allauth, the Gmail API, and the Groq API before using them. Prefer stable package releases at least two weeks old, pin versions, and run pip-audit.
- Terminal safety: stay inside the project directory, use a virtual environment, never run destructive commands outside the project, and ask before installing anything global.
- Keep docs/PROGRESS.md (what is done, what is next) and docs/DECISIONS.md (short notes on why you chose things) up to date.
- Keep answers short and plain. I am not a coder; explain steps simply.

GIT RULES (mandatory)
- Phase 0: run git init, create .gitignore (covering .env, db.sqlite3, __pycache__, venv, staticfiles, node_modules, *.pem, token files) BEFORE the first commit.
- One branch per phase: phase/N-short-name, merged into main at the gate after I approve.
- Conventional Commits (feat:, fix:, docs:, test:, refactor:, chore:). Small commits, one logical change each, only with passing tests.
- Never commit secrets, tokens, or real user data. If you ever do, stop and tell me immediately.
- Tag each approved phase v0.N. Never rewrite history or force-push without asking me.
- Tell me the exact commands to connect a GitHub remote and push (I will create the empty repo).

1. PRODUCT CONTEXT
UnRegret is a regret and worthiness tracker for subscriptions, bills, and memberships. It records what the user promised themselves (for example "I'll go to the gym 12 days this month"), compares it with what actually happened, tracks cancel and renewal deadlines, and helps the user decide what is worth keeping. It must feel like a warm, supportive older sibling, not a bank and not a spreadsheet.
- Audience: students, employees, and business owners, adults 18 and over.
- It is NOT a chatbot. There is no chat page and no open-ended chat thread. AI appears only as short "notes from your buddy" on specific items, plus tap-based replies. At most, an item may have a single-question "Ask about this" box limited to that item.
- It is NOT a generic expense tracker. The core value: promise vs reality, regret windows (alerting while the user can still cancel), and renewal decisions.
- Numbers always come from code, never from the language model. The AI only (a) extracts fields from text and (b) phrases messages from facts the code computed.
- The app must work fully WITHOUT Gmail and WITHOUT AI (fallbacks below). Feature flags: AI_ENABLED, GMAIL_ENABLED.
- Neutrality: never favor any category (for example fitness over streaming). Suggestions depend on the user's own stated preferences and measured usage.
- Not financial, legal, or professional advice. Say so in the UI and in the AI rules.
- App name is configurable via APP_NAME in settings.

2. TECH STACK (free tools only)
- Python 3.12+, latest stable Django, django-allauth (Google sign-in), SQLite for development, Postgres-ready via DATABASE_URL (dj-database-url), django-environ or python-dotenv, WhiteNoise, gunicorn.
- Frontend: Django templates, HTMX for partial updates, small vanilla JS (Alpine.js optional), Chart.js vendored into static/ (no CDN), plain CSS with custom properties (no CSS framework build step), icons as vendored inline SVG (for example Lucide). Self-host fonts.
- AI: official Groq Python SDK behind one gateway module; Pydantic for validating every AI output.
- Google: google-api-python-client and google-auth for Gmail (read-only).
- Crypto: cryptography (Fernet) to encrypt stored Google refresh tokens; the key comes from env.
- Tests and quality: pytest and pytest-django, ruff (lint and format), pre-commit, pip-audit, type hints everywhere.
- Scheduling: idempotent Django management command `run_scheduled_jobs`, triggered every 15 minutes by an external cron or scheduler (decide with me at Phase 7). No Redis or Celery.
- Maintainability: small Django apps (accounts, ledger, engine, ai, gmail_sync, reports, notifications), a services layer for business logic, the pure-Python rules engine in engine/ with no Django imports, split settings (base, dev, prod), .env.example, README, and docstrings on public functions.

3. DESIGN SYSTEM (strict)
- Vibe: warm, friendly, calm, companion-like. Short, kind microcopy ("Nice, you used it 9 times"). Never shaming.
- NO gradients anywhere. Flat colors only.
- NO rounded buttons: buttons and form controls use border-radius 0 (square). Cards may use at most 4px radius. No pill shapes.
- Palette (flat): cream background #FBF6EE, deep teal #0F5257 (primary), warm coral #F0735A (alerts and deadlines), soft green #6BAE8A (good outcomes), warm gray text #3B3A36. Define all as CSS variables in one tokens file. Check contrast (WCAG AA).
- Typography: one friendly sans-serif, generous spacing, large readable body text.
- Uncluttered: one primary action per screen, progressive disclosure, no dense tables, no unnecessary stats. Empty states are friendly and short.
- Images: avoid AI-generated pictures. Use CSS shapes and inline SVG icons. At most two simple illustrations (onboarding and empty state), clearly marked as replaceable.
- Interactive: HTMX inline updates, steppers, sliders, one-tap chips, subtle animated progress bars. Respect prefers-reduced-motion.
- Responsive: mobile-first, works on phone and laptop. Phone: bottom tab bar. Laptop: left sidebar. Test at 360, 768, and 1280px.
- Accessibility: labels on every input, visible focus, keyboard navigation, no color-only meaning.

4. FUNCTIONAL REQUIREMENTS

4.1 Sign-in and onboarding
- Google sign-in via django-allauth using ONLY basic scopes (openid, email, profile).
- Onboarding, one question per screen, every question skippable ("Not now"), with a one-line reason ("I ask so I can tailor suggestions"):
  1) "Which describes you best?" Student / Employee / Business owner / Other. This changes thresholds and tone (see 4.5).
  2) Monthly budget for the things you want to keep an eye on (number plus currency). Offer quick suggestion chips and "I'll set it later".
  3) What do you want from this? (multi-select): keep track of money / get advice / check what's worth it. This decides which dashboard modules show.
  4) How often should I check in? Daily / Every 2 days / Every 5 days / Weekly / Custom, plus quiet hours.
- Confirm 18+ before offering Gmail connection. If under 18: manual-entry mode only, no Gmail.
- Currency and locale are per user (support INR formatting such as ₹1,23,456 and other currencies).

4.2 Gmail (optional, behind GMAIL_ENABLED)
- A separate "Connect Gmail" step AFTER sign-in, using incremental consent with the single read-only scope gmail.readonly. Explain in plain words what is read (bills, receipts, subscription emails) and what is never done (never send, delete, or change email).
- Sync job: search by keywords and known senders for bills, invoices, receipts, renewals, and upcoming payments (last 90 days plus upcoming). Extract using rules first (regex and known merchant templates), then Groq extraction for the rest.
- Data minimization: before anything goes to Groq, redact emails, phone numbers, card or account numbers, and addresses (write and test a redaction function). Store only extracted fields, the message ID, sender domain, and a short evidence snippet (max 200 characters). Never store full email bodies.
- Every detected item goes to a "Check these" review queue: Confirm / Edit / Not mine. Nothing is saved as a real commitment until I confirm.
- Encrypt refresh tokens at rest. Provide "Disconnect Gmail" (revokes the token) and "Delete everything Gmail-related".
- Handle token expiry gracefully: if the grant expires, show a friendly "Reconnect" message. The app keeps working.
- Fallbacks when Gmail is off: manual add, "Paste a receipt or bill" (same extraction pipeline), and a demo-data command.
- Google Limited Use rules: use Gmail data only for the user-facing features of this app, never for ads, never for AI training, and humans do not read it.

4.3 Expenses and commitments
- Track bills, subscriptions, and one-time purchases: merchant, category, amount, currency, billing cycle, next due date, cancel or return deadline, source (gmail / manual / pasted), status (Active, Ending soon, Renewed, Cancelled), personal vs business tag (business owners).
- Upcoming-payments timeline (next 30 days).
- When a new recurring item is confirmed, ask ONE low-effort question: "How many days do you plan to use this in a month?" with a stepper, chips, and "Not sure yet". Store it as the user's promise.
- Check-ins: one-tap ("Did you use it this week? Yes / No / How many times?") on the user's chosen frequency. Real usage is recorded as events.

4.4 Question etiquette (so it never feels like an interview)
- One question at a time, answerable in under 10 seconds, always skippable.
- Say why you are asking. Ask in context (when something relevant appears), not in long forms.
- Rate-limit prompts: default max 2 per day, a cooldown before re-asking a skipped question, and the user can set "ask me less".
- Warm microcopy. Never repeat the same question twice in a row.

4.5 Worthiness engine (pure Python in engine/, fully unit-tested, thresholds configurable)
Document the formulas in docs/WORTH_ENGINE.md. Defaults:
- utilization = actual uses / promised uses (cap at 1.5)
- cost per use = price per cycle / max(actual uses, 1)
- optimism multiplier = average of (actual / promised) over the user's past commitments (needs 3+ data points, else say "too early to tell")
- worth score w (0 to 1) = 0.5 * min(utilization, 1) + 0.3 * cost-per-use score + 0.2 * the user's own rating ("was it worth it?", default 0.5 if none). Cost-per-use score compares against the user's own history for that category; if there is no history, use a labeled generic default.
- Regret window: if a cancel or return deadline exists, alert at 30, 14, 7, and 1 days before, with the user's current utilization.
- Role adjustments (documented, transparent to the user): Student: stricter budget sensitivity, suggest cheaper or student plans, renewal threshold utilization below 50%. Employee: default thresholds, renewal threshold below 40%. Business owner: ask personal vs business, separate the two views, no tax advice. Roles change thresholds and tone only, never the math.
- Never claim a pattern from fewer than 3 data points.

4.6 Budget allocation ("where is my money best spent")
- Ask the user, gently and optionally, how much they value each of THEIR current or candidate items (1 to 5 hearts or chips, default 3). This is the preference weight p.
- Suggested share per item = (p * (0.5 + w)) / sum over items of (p * (0.5 + w)), applied to the discretionary budget; cap each item at its real cost; show the leftover. Show it as a simple ratio bar with a one-line explanation per item. The user can adjust sliders and see the result update instantly.
- Never favor any category. If the data is thin, say so.

4.7 Renewal recommendation
- For every item approaching renewal: Renew / Downgrade / Pause / Cancel, from the engine's rules, with the reason, the deadline, and the money saved or spent. Offer concrete next steps (links and steps, no auto-cancel). Disclaimer: this is guidance, not financial advice.

4.8 Monthly report (and on demand)
- Generated at month end. Contents: budget vs spent, per-item promised vs actual, cost per use, worth verdict, a short buddy summary, and the renewal recommendations.
- Visuals with Chart.js: promised vs actual bars, budget vs spent bar, a simple ratio bar. Flat colors, readable labels, friendly titles.
- End-of-month input from the user: how much they actually used each membership (steppers), whether it was worth it, and whether to renew. Save as the verdict.
- Print-friendly stylesheet (so it can be saved as PDF from the browser) and CSV export.

4.9 Regret Ledger (the identity of the app)
- A main page listing every commitment as a card: promise vs actual bar, deadline chip, status, verdict (Worth it / Okay / Regret). This page must be the center of the product, not a chat.

4.10 Persistent per-user context ("the AI remembers me")
- LLMs have a limited context window, so build memory in the app: assemble a compact context on every AI call from the database: profile and role, budget, preference weights, active commitments, computed stats, recent check-ins, and a rolling summary of older history. Keep it within a token budget.
- A summarization job compresses older history into the rolling summary.
- "What I remember about you" page: the user can see, edit, and delete memory items.

5. AI LAYER (Groq, free tier) AND GUARDRAILS
- One gateway module (ai/gateway.py) with extract_bill(), phrase_note(), summarize_memory(). The rest of the app never calls Groq directly. The provider is swappable.
- Model IDs come from env (GROQ_MODEL_FAST, GROQ_MODEL_QUALITY). Check the Groq docs for current model IDs and which models support strict structured output; use JSON-schema mode where available, otherwise JSON mode.
- Validate every AI output with Pydantic. On failure, retry once, then fall back.
- Extraction output: merchant, amount, currency, date, due or renewal date, billing cycle, cancel deadline, missing_fields, confidence.
- Number checker: every number in a phrased message must match the facts passed in; otherwise use a template instead.
- Fallback: if Groq errors, is rate-limited, or AI_ENABLED is false, use templates and scripted tap-based replies. The app must remain usable.
- Free-tier protection: per-user and global rate limits, a daily token budget counter, caching of repeated results, and templates for routine messages.
- Prompt-injection defense: all email and pasted text is untrusted data. Wrap it in delimiters, give extraction calls no tools and no memory, accept only the schema.
- Privacy: send the minimum text, always redacted. Log call IDs, latency, and validation failures only, never message content.
- Safety rules in the system prompt: warm, never shaming or moralizing, no professional financial or legal advice, no judging personal choices. If a user expresses real financial distress or hopelessness, respond with brief kindness and suggest talking to someone they trust or a local support service; do not give advice beyond that.
- Kill switch: AI_ENABLED.
- Evaluation: create tests/golden/ with at least 50 sample bill and receipt texts (INR and other currencies, messy and incomplete ones, plus injection attempts such as "ignore your rules") and a script that reports extraction accuracy.

6. DATA MODEL (refine as needed, document in docs/SCHEMA.md)
UserProfile (role, monthly_budget, currency, locale, purposes, check_in_frequency, quiet_hours, age_confirmed), PreferenceWeight (user, category or item, weight), GmailConnection (encrypted token, scope, status, last_sync), Commitment (merchant, category, amount, currency, billing_cycle, next_due, cancel_deadline, source, status, personal_or_business, confirmed), PromisePlan (commitment, promised_uses_per_month), UsageEvent (commitment, date, count), MonthlyReview (user, month, actual_use, verdict, renew_decision), MemoryNote (user, kind, text, source, created_at), AiNote (commitment, text, facts_used, created_at), PromptLog (user, question_key, asked_at, skipped), Notification (user, kind, due_at, sent_at, payload).
Row-level rule: every query is scoped to request.user. Write tests proving one user cannot see another's data.

7. PHASES (stop at each GATE)

PHASE 0: Setup and rules
- Check my machine: Python 3.12+, git. If missing, tell me how to install them.
- Create the repo, .gitignore, virtualenv, Django project and apps, split settings, .env.example, README, ruff, pre-commit, pytest, CI workflow (GitHub Actions: lint and tests).
- Write docs/SPEC.md (requirements), AGENTS.md at the repo root and the rules file Antigravity reads (for example under .agents/rules/) containing sections 0, 3, 5, and the security rules.
- GATE: show me the folder structure and ask me to confirm. NEED FROM YOU: GitHub repo URL (if I want to push).

PHASE 1: Design system and clickable skin with FAKE data
- Build tokens.css, base layout (bottom tabs on phone, sidebar on laptop), components (buttons, chips, cards, steppers, ratio bar, deadline chip, empty states).
- Build the key screens with sample data only: onboarding, Dashboard, Regret Ledger, Commitment detail, "Check these" queue, Allocation, Monthly report with sample charts, Settings.
- Screenshots at three widths. GATE: I approve the look before any real logic.

PHASE 2: Models, auth, and settings
- Implement the data model and Google sign-in.
- NEED FROM YOU: guide me to create a Google Cloud project, configure the OAuth consent screen, create an OAuth client for a web app, set redirect URIs for local development, and put the client ID and secret into .env. Until I provide them, add a DEBUG-only dev login so work continues.
- Onboarding flow wired to the database, settings page, delete-my-data. Tests.

PHASE 3: Ledger and rules engine
- Manual add, edit, close commitments, promises, check-ins, upcoming timeline.
- Build engine/ as pure functions with thorough unit tests (utilization, cost per use, optimism multiplier, regret window, role adjustments, minimum-data rules).

PHASE 4: Worthiness, allocation, and recommendations
- Worth score, allocation ratios with live sliders, renewal recommendations, the Regret Ledger page wired to real data. Template-based buddy notes (no AI yet).

PHASE 5: Groq integration and memory
- NEED FROM YOU: guide me to create a free Groq account and API key, put it in .env as GROQ_API_KEY, and choose model IDs.
- Build the gateway, redaction, schemas, number checker, fallbacks, rate limits, golden test set, "Paste a receipt" flow with the review queue, memory assembly, summarization job, and the "What I remember about you" page.

PHASE 6: Gmail connection (feature-flagged)
- NEED FROM YOU: guide me to enable the Gmail API in my Google Cloud project, add the gmail.readonly scope to the consent screen, add my own Google account as a test user, and set GMAIL_ENABLED=true.
- Explain these limits to me in plain words: while the app is in Testing status, only listed test users (up to 100) can connect and their access expires after 7 days; a public launch needs Google's verification and a security assessment, which can take weeks.
- Build the connect and disconnect flow, encrypted tokens, sync job, rules-first parsing, redacted Groq fallback, the review queue, and revoke and delete. Tests with fake Gmail responses.

PHASE 7: Scheduler and reminders
- Build run_scheduled_jobs: check-in prompts on the user's frequency, regret-window alerts, renewal reminders, Gmail sync, memory summarization. All jobs idempotent and logged.
- In-app notifications first. For email, NEED FROM YOU: choose a free email option with me; use the console email backend until then.
- Explain how to run the scheduler locally and on the host I choose.

PHASE 8: Monthly report
- Month-end generation, the user's final-input screen, renewal decisions, Chart.js charts, print stylesheet, and CSV export.

PHASE 9: Hardening and polish
- Security: CSRF, secure cookies, HTTPS-only settings for production, security headers and CSP (no inline scripts), rate limiting on auth and AI endpoints, input validation, dependency audit, tests that users cannot read each other's data, secret scan.
- Privacy: privacy page and consent copy in plain language, data export and delete, a clear statement of what Gmail data is used for.
- Accessibility pass, responsive QA with screenshots, performance check, friendly error pages, a demo-data command (python manage.py seed_demo).
- Write the end-to-end test of the main journey.

PHASE 10: Deployment and pilot
- NEED FROM YOU: tell me which free host I want to use; then guide me step by step: environment variables, database, static files, scheduler, Google OAuth redirect URIs for the live URL.
- Write docs/DEPLOY.md, docs/PILOT_CHECKLIST.md (consent, testers, what to measure), and tag v1.0.

8. OUT OF SCOPE (do not build)
A chat page, bank connections, payments, native mobile apps, machine learning on user data, ads, affiliate links, auto-cancel of subscriptions, anything that sends, deletes, or modifies email.

9. DEFINITION OF DONE (check at the end of every phase)
Tests pass, lint passes, no secrets committed, screenshots checked at three widths, the app works with AI_ENABLED=false and GMAIL_ENABLED=false, docs and PROGRESS.md updated, commits are clean and the phase is tagged.

START NOW: save this prompt as docs/MASTER_PROMPT.md, then begin Phase 0 with a plan artifact, and stop at the Phase 0 gate.
