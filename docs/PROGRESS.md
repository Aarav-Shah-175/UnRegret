# UnRegret Progress

## Current Status
- **Active Phase:** Phase 4 — Worthiness, allocation, and recommendations (awaiting Gate 4 review)
- **Active Branch:** `phase/4-worth-allocation`
- **Latest Tag:** `v0.3` (pushed `main`, `v0.0`, `v0.1`, `v0.2`, `v0.3` to `origin`)

## Completed
- [x] **Phase 0 (`v0.0`):** Repo setup, `.gitignore`, Python 3.12 `venv/`, split settings, app skeletons, pure-Python `engine/`, `SPEC.md`, `AGENTS.md`, Antigravity rules, CI, and baseline checks.
- [x] **Phase 1 (`v0.1`):** Flat design system (`tokens.css`, `app.css`), self-hosted `DM Sans` / `HTMX` / `Chart.js` / `Lucide` icons, and all 8 clickable sample-data screens verified at `360px`, `768px`, and `1280px`.
- [x] **Phase 2 (`v0.2`):** Full data schema (`SCHEMA.md`), Google Sign-In (`openid`, `email`, `profile`), `DEBUG`-only dev login, 4-step onboarding, Settings (`₹1,23,456` formatting), and delete-my-data flow.
- [x] **Phase 3 (`v0.3`):** Pure-Python `engine/rules.py` (utilization, cost per use, min-3 optimism multiplier, `30/14/7/1` regret windows, role thresholds), user-scoped Regret Ledger CRUD, post-creation monthly promise prompt, one-tap HTMX OOB check-ins, `<dialog>` closing modal, and 30-day upcoming timeline.
- [x] **Phase 4:**
  - Wrote [phase-4-plan.md](./artifacts/phase-4-plan.md) and updated [WORTH_ENGINE.md](./WORTH_ENGINE.md).
  - Implemented `engine/worth.py`: `compute_cost_per_use_score`, `compute_worth_score`, `recommend_renewal_action`, `compute_budget_allocation`, `build_template_buddy_note`, and `answer_template_question`.
  - Built `/ledger/allocation/` ("Where is my money best spent?") with accessible native sliders (`PreferenceWeight` persistence), flat ratio bar, currency-aware live recalculation, and thin-data note below 3 commitments.
  - Wired Worth Score + rating chips (`MonthlyReview.user_rating`), template Buddy Notes + tap replies, `Renew / Downgrade / Pause / Cancel` recommendations, and Ledger `Worth it` / `Regret` filters cleanly.
  - Verified `51 passed` in `pytest`, `ruff`, `pre-commit`, `pip-audit`, and Chrome screenshots across `360px`, `768px`, and `1280px` (including side-by-side grid alignment polish).
  - Wrote [phase-4-walkthrough.md](./artifacts/phase-4-walkthrough.md).

## Next Up
- Merge `phase/4-worth-allocation` into `main`, tag `v0.4`, and push to `origin` once Gate 4 is approved.
- **Phase 5:** Groq SDK gateway (`ai/gateway.py`), redaction, Pydantic structured validation, golden test set (`tests/golden/`), `"Paste a receipt"` + `"Check these"` review queue, memory assembly, summarization, and `"What I remember about you"` page.
