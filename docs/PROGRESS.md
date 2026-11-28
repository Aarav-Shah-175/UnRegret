# UnRegret Progress

## Current Status
- **Active Phase:** Phase 3 — Ledger and rules engine (awaiting Gate 3 review)
- **Active Branch:** `phase/3-ledger-engine`
- **Latest Tag:** `v0.2` (pushed `main`, `v0.0`, `v0.1`, `v0.2` to `origin`)

## Completed
- [x] **Phase 0 (`v0.0`):** Repo setup, `.gitignore`, Python 3.12 `venv/`, split settings, app skeletons, pure-Python `engine/`, `SPEC.md`, `AGENTS.md`, Antigravity rules, CI, and baseline checks.
- [x] **Phase 1 (`v0.1`):** Flat design system (`tokens.css`, `app.css`), self-hosted `DM Sans` / `HTMX` / `Chart.js` / `Lucide` icons, and all 8 clickable sample-data screens verified at `360px`, `768px`, and `1280px`.
- [x] **Phase 2 (`v0.2`):** Full data schema (`SCHEMA.md`), Google Sign-In (`openid`, `email`, `profile`), `DEBUG`-only dev login, 4-step onboarding, Settings (`₹1,23,456` formatting), and delete-my-data flow (`21 passed`).
- [x] **Phase 3:**
  - Wrote [phase-3-plan.md](./artifacts/phase-3-plan.md) and [WORTH_ENGINE.md](./WORTH_ENGINE.md).
  - Implemented pure-Python `engine/rules.py` & `engine/__init__.py` (utilization cap `1.5`, cost per use `price / max(actual, 1)`, minimum-3 optimism multiplier, `30/14/7/1` regret windows, role thresholds, and cycle normalization) with zero Django imports.
  - Built user-scoped Regret Ledger (`Commitment`, `PromisePlan`, `UsageEvent`) views for manual add, edit, closing (`<dialog>`), post-creation monthly promise prompt (chips, stepper, `"Not sure yet"`), one-tap HTMX OOB check-ins, 30-day upcoming timeline, and wired signed-in Dashboard.
  - Hardened `/accounts/dev-login/` to enforce `settings.DEBUG` at view entry prior to method checking so `@override_settings(DEBUG=True)` tests stay deterministic regardless of `.env`.
  - Verified `41 passed` in `pytest` (including cross-user 404 isolation and `AI_ENABLED=false` / `GMAIL_ENABLED=false`), `ruff`, `manage.py check`, `pip-audit`, and Chrome screenshots at `360px`, `768px`, and `1280px`.
  - Wrote [phase-3-walkthrough.md](./artifacts/phase-3-walkthrough.md).

## Next Up
- Merge `phase/3-ledger-engine` into `main`, tag `v0.3`, and push to `origin` once Gate 3 is approved.
- **Phase 4:** Weighted worth score, Re-allocate budget sliders + Chart.js visuals, Renew/Downgrade/Pause/Cancel nudges, and printable Monthly Review report.
