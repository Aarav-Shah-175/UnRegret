# Phase 4 Walkthrough: Worthiness, Allocation, and Recommendations

**Branch:** `phase/4-worth-allocation`
**Plan:** [phase-4-plan.md](./phase-4-plan.md)
**Engine Specs:** [WORTH_ENGINE.md](../WORTH_ENGINE.md)

## What Was Built

### 1. Pure-Python Worthiness, Allocation & Recommendation Engine (`engine/`)
Implemented in `engine/worth.py` with **zero Django imports** (enforced by `tests/test_engine_boundary.py`):
- **Cost-per-use baseline & worth score (`compute_cost_per_use_score`, `compute_worth_score`):**
  - Uses $w = 0.5 \cdot \min(\text{utilization}, 1.0) + 0.3 \cdot \text{cost\_score} + 0.2 \cdot \text{rating\_norm}$.
  - Compares `cost_per_use` against the user's own historical median in that category when present, or falls back to a labeled currency generic baseline (`Generic baseline (INR 200.00)` / `USD 5.00`, etc.).
  - Defaults missing `"was it worth it?"` ratings to `0.5`, defaults missing monthly promises to neutral `0.5`, and flags thin data cleanly (`data_thin = True`).
- **Renewal Recommendations (`recommend_renewal_action`):**
  - Emits `Renew`, `Downgrade`, `Pause`, or `Cancel` from the user's role threshold (`50%` Student, `40%` Employee/Business/Other) with reasons, deadlines, estimated monthly spend/savings, manual next steps (no auto-cancel), student/cheaper-tier reminders when appropriate, and an explicit non-financial-advice disclaimer.
- **Discretionary Budget Split (`compute_budget_allocation`):**
  - Allocates shares via $\frac{p \cdot (0.5 + w)}{\sum p \cdot (0.5 + w)}$, capped at each item's real monthly cost, reporting leftover breathing room, one-line explanations, and a thin-data note when fewer than 3 active commitments exist. Neutral across all categories.
- **Template-Based Buddy Notes (`build_template_buddy_note`, `answer_template_question`):**
  - Generates supportive companion notes and scripted tap-reply answers from computed facts with zero LLM calls (plus gentle supportive guidance if distress keywords appear).

### 2. Real Allocation, Worth Ratings & Buddy UI (`ledger/`, `static/`)
- **Allocation Screen (`/ledger/allocation/`):** Powered by user-owned active recurring commitments (`summarize_user_allocation`), featuring native `<input type="range">` preference sliders (`1..5`, dynamic `aria-valuetext`, square styling, zero gradients), instant client-side share/ratio-bar recalculation across INR/USD/EUR/GBP/etc., and database persistence via `PreferenceWeight`.
- **Detail Screen (`/ledger/<pk>/`):** Added HTMX **Worth Score & Rating** card (`POST /ledger/<pk>/rate/` persisting importance weights in `PreferenceWeight` and ratings in current-month `MonthlyReview`), **Note from your buddy** template panel with tap replies & scoped single-question box (`POST /ledger/<pk>/note-reply/`), and **Renewal Recommendation** card. Every HTMX check-in or rating updates sibling detail cards together via `hx-swap-oob="outerHTML"`.
- **Ledger List & Dashboard:** Added worth scores, recommendations, and `Worth it` / `Regret` filter chips on `/ledger/`, linked **Budget** nav to `/ledger/allocation/` when signed in, and fixed `.card-grid` / `.grid-2` card top alignment in `static/css/app.css`.

### 3. Tests Added
- `tests/test_worth_allocation.py`: Unit tests for category history vs generic cost baselines, worth weights and defaults, all 4 renewal actions + role threshold shifts, cost-capped budget allocation + category neutrality, and template buddy notes.
- `tests/test_phase4_flows.py`: Integration tests for persisting ratings & importance weights, HTMX OOB swaps, template buddy replies with `AI_ENABLED=false`, thin-data warning (`< 3` vs `3+`), allocation slider saving, ledger verdict filtering, and 404 cross-user isolation.

## How to Run & Test
1. Activate `venv\Scripts\Activate.ps1` and start the server (`.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000`).
2. Visit `/ledger/`, click into any commitment to rate or ask template questions, and open **Budget** (`/ledger/allocation/`) to adjust sliders and save importance ratings.
3. Run the automated suite: `.\venv\Scripts\pytest.exe`.

## Verification Results
- `.\venv\Scripts\pre-commit.exe run --all-files`, `.\venv\Scripts\ruff.exe check .`, and `.\venv\Scripts\ruff.exe format --check .` -> passed (`89` files formatted cleanly).
- `.\venv\Scripts\python.exe manage.py check` & `makemigrations --check --dry-run` -> clean.
- `.\venv\Scripts\pytest.exe` -> **51 passed** (`tests/test_worth_allocation.py`, `tests/test_phase4_flows.py`, plus all earlier suites).
- `.\venv\Scripts\pip-audit.exe` -> zero known vulnerabilities found.
- Live Chrome QA across `/ledger/`, `/ledger/<pk>/`, and `/ledger/allocation/` at `360px`, `768px`, and `1280px` widths -> zero console errors, `0px` square buttons/sliders, flat ratio bar, HTMX updates verified, and flush 2-column grid alignment confirmed after CSS fix.

## Still Open (Phase 5+)
- **Phase 5:** Redacted Groq SDK gateway (`ai/gateway.py`), Pydantic validation, fallback templates, golden test set (`tests/golden/`), `"Paste a receipt"` + `"Check these"` queue, per-user AI memory, and `"What I remember about you"` screen.
