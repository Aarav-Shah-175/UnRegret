# UnRegret Progress

## Current Status
- **Active Phase:** Phase 1 — Design system and clickable skin (awaiting Gate 1 review)
- **Active Branch:** `phase/1-design-skin`
- **Latest Tag:** `v0.0`

## Completed
- [x] **Phase 0 (`v0.0`):** Repo setup, `.gitignore`, Python 3.12 `venv/`, split settings, app skeletons, pure-Python `engine/`, `SPEC.md`, `AGENTS.md`, Antigravity rules, CI, and baseline checks.
- [x] **Phase 1:**
  - Wrote [phase-1-plan.md](./artifacts/phase-1-plan.md).
  - Vendored self-hosted `DM Sans` fonts, `htmx.min.js`, `chart.umd.min.js`, and inline Lucide SVG icons (`templates/partials/icon.html`).
  - Created `static/css/tokens.css`, `static/css/app.css`, `static/js/app.js`, and `static/js/charts.js` with strict flat palette, square controls (`border-radius: 0`), `4px` cards, WCAG AA contrast pairs, reduced-motion opt-ins, and print stylesheet.
  - Built all 8 clickable skin screens with sample data (`config/skin_data.py`, `templates/skin/`) and HTMX partials.
  - Added tests (`tests/test_skin.py`) and verified `pytest` (`13 passed`), `ruff`, `pip-audit`, and Chrome screenshots across `360px`, `768px`, and `1280px` (including fixing 6 spotted visual polish issues).
  - Wrote [phase-1-walkthrough.md](./artifacts/phase-1-walkthrough.md).

## Next Up
- Merge `phase/1-design-skin` into `main` and tag `v0.1` once Gate 1 is approved.
- **Phase 2:** Implement database models, Google sign-in (`django-allauth` + DEBUG-only dev login), wired onboarding, settings, and delete-my-data.
