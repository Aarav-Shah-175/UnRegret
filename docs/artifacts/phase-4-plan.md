# Phase 4 Implementation Plan: Worthiness, Allocation, and Recommendations

**Branch:** `phase/4-worth-allocation`
**Target tag upon approval:** `v0.4`
**Prerequisites:** Gate 3 approved (`v0.3` merged to `main` and tagged).

## Goal
Implement deterministic worth scoring (`w`), category-neutral discretionary budget allocation with live persisted preference sliders, concrete `Renew / Downgrade / Pause / Cancel` recommendations, and template-based buddy notes across the real Regret Ledger, Commitment Detail, and Allocation pages.

## Architecture & Scope

### 1. Pure-Python Worthiness, Allocation & Recommendation Math (`engine/`)
Added in `engine/worth.py` (zero Django imports, re-exported by `engine/__init__.py` and verified by `tests/test_engine_boundary.py`):
- `compute_cost_per_use_score(cost_per_use, category_history_costs=(), currency="INR", thresholds=None)`:
  - Compares against user's own cost-per-use history in that category; falls back to labeled currency-aware generic defaults when no history exists.
- `compute_worth_score(utilization, cost_per_use, ..., user_rating=None)`:
  - $w = 0.5 \cdot \min(\text{utilization}, 1.0) + 0.3 \cdot \text{cost\_score} + 0.2 \cdot \text{rating\_norm}$ (defaults missing rating to `0.5`, and missing promise to neutral utilization `0.5` while flagging `data_thin=True`).
  - Produces verdict (`Worth it` / `Okay` / `Regret`), human breakdown, and thin-data flag.
- `recommend_renewal_action(utilization, worth_score, role_config, days_to_deadline, monthly_cost, actual_uses, cancel_deadline_label)`:
  - Emits `Renew`, `Downgrade`, `Pause`, or `Cancel` with calm explanation, deadline note, estimated spend/savings, manual next steps, student/cheaper plan reminder for Student role, and non-advice disclaimer.
- `compute_budget_allocation(items, discretionary_budget)`:
  - Exact share $\frac{p \cdot (0.5 + w)}{\sum p \cdot (0.5 + w)} \cdot B$ capped at each item's real cost, returning item shares, percentage widths, leftover breathing room, one-line explanation per item, and thin-data flag when fewer than 3 items exist.
- `build_template_buddy_note(...)`:
  - Produces warm, non-shaming template buddy notes and deterministic tap-reply answers directly from engine numbers (zero LLM calls).

### 2. Services, Views & Interactive UI (`ledger/`, `accounts/`)
Strictly scoped to `request.user`:
- `ledger/services.py`:
  - Persist and load `PreferenceWeight` (`1..5`) per commitment.
  - Persist and load current-month `MonthlyReview.user_rating` (`Regret 1` / `Okay 3` / `Worth it 5`) via `POST /ledger/<pk>/rate/`.
  - Wire `CommitmentSummary` with `worth_result`, `recommendation`, `preference_weight`, `user_rating`, and `buddy_note`.
  - Add `summarize_user_allocation(user)` combining active commitments, worth scores, and preference weights.
- Routes & Views (`ledger/urls.py`, `templates/base.html`):
  - `GET/POST /ledger/allocation/` — Real "Where is my money best spent?" page with accessible native sliders (`<input type="range">`, live JS recalculation + `aria-valuetext`, square styling, zero gradients), stacked ratio bar, thin-data banner, and DB persistence for weights.
  - `POST /ledger/<pk>/rate/` — HTMX / POST handler saving preference weight (`1..5`) and/or worthiness rating (`1 / 3 / 5`).
  - `POST /ledger/<pk>/note-reply/` — Scoped tap-reply / template single-question handler for commitment detail (`no AI yet`, template fallback when `AI_ENABLED=false`).
  - Enhanced `/ledger/`, `/ledger/<pk>/`, and `/` Dashboard with worth verdicts, renewal recommendations, buddy notes, and nav `"Budget"` wired to `/ledger/allocation/` when signed in.

## Verification Plan
1. Unit tests in `tests/test_worth_allocation.py` covering worth score bounds & defaults (`0.5` when unrated), category-history vs generic cost-score baseline, allocation math & cost caps & zero-budget edge cases, all 4 renewal outcomes (`Renew`/`Downgrade`/`Pause`/`Cancel`), role threshold effects (`Student` vs `Employee`), and template buddy-note neutrality.
2. Integration & isolation tests in `tests/test_ledger.py` (or `tests/test_allocation.py`) proving DB persistence of `PreferenceWeight` and ratings, allocation POST/GET, template buddy-note replies, and `404` cross-user isolation on every new route.
3. Full lint/format/security (`ruff`, `pre-commit`, `manage.py check`, `pytest`, `pip-audit`) and Chrome screenshots at `360px`, `768px`, and `1280px` across Ledger, Detail (worth + buddy note + recommendation), and Allocation sliders.
