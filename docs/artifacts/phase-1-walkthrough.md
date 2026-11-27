# Phase 1 Walkthrough: Design System and Clickable Skin

**Branch:** `phase/1-design-skin`
**Plan:** [phase-1-plan.md](./phase-1-plan.md)

## What Was Built
1. **Self-Hosted Assets (Zero CDNs, >= 2 Weeks Old):**
   - Vendored `DM Sans` WOFF2 font files (weights `400`, `500`, `700`) from `@fontsource/dm-sans@5.3.0` (`2026-07-19`) into `static/fonts/`.
   - Vendored `htmx.min.js` from `htmx.org@2.0.11` (`2026-09-22`) into `static/vendor/`.
   - Vendored `chart.umd.min.js` from `chart.js@4.6.1` (`2026-10-22`) into `static/vendor/`.
   - Vendored inline Lucide SVG icon paths (`lucide-static@1.73.0`, `2026-11-14`) into `templates/partials/icon.html`.
2. **Design System (`tokens.css` + `app.css`):**
   - Strict flat palette: cream `#FBF6EE`, deep teal `#0F5257`, warm coral `#F0735A` (with WCAG AA ink `#A63B24` and tint `#FCE7E2`), soft green `#6BAE8A` (with WCAG AA ink `#1E5B3E` and tint `#E4F1E9`), warm gray `#3B3A36`. Zero gradients anywhere.
   - Strict geometry: square controls (`border-radius: 0` on buttons, inputs, chips, badges, progress tracks, ratio segments, range thumbs) and `4px` max radius on cards.
   - Single semantic `<nav aria-label="Primary">` adapting from a fixed mobile bottom tab bar (`< 768px`) to a sticky left sidebar (`>= 768px`), plus skip link, `aria-current="page"`, `:focus-visible`, `@media (prefers-reduced-motion: no-preference)` transitions, `@media (forced-colors: active)`, and `@media print` report rules.
   - Two replaceable flat geometric SVG illustrations (`templates/partials/illustration_onboarding.html` and `templates/partials/illustration_empty.html`).
3. **Clickable Screens with Sample Data (`config/skin_data.py`, `templates/skin/`):**
   - **Dashboard (`/`)**: Greeting, HTMX one-tap check-in card, active regret-window alerts, 30-day upcoming timeline, and review queue nudge.
   - **Onboarding (`/skin/onboarding/`)**: 4-step single-question wizard with progress bar, quick budget chips, multi-select purposes, check-in rhythm/quiet hours, 18+ confirmation, and "Not now" skips.
   - **Regret Ledger (`/skin/ledger/` & `?empty=1`)**: Filter chips, commitment cards with promise-vs-actual bars, deadline chips, status/verdict badges (icon + text), and replaceable empty state.
   - **Commitment Detail (`/skin/ledger/<slug>/`)**: Live `-`/`+` usage stepper, template buddy note + tap replies, single-question "Ask about this" box (not a chat thread), and renewal recommendation with concrete next steps.
   - **"Check these" Queue (`/skin/queue/`)**: HTMX `Confirm` / `Edit` / `Not mine` card actions plus "Paste a receipt or bill" preview.
   - **Budget Allocation (`/skin/allocation/`)**: Live range sliders (1–5 preference weights) updating `(p * (0.5 + w)) / sum` capped at real cost, leftover amount, and segmented flat `.ratio-bar`.
   - **Monthly Report (`/skin/report/`)**: Two Chart.js bar charts (`Promised vs. actual uses` and `Budget vs. spent`) with accessible semantic tables, discretionary ratio bar, month-end steppers/selects, and print button.
   - **Settings (`/skin/settings/`)**: Role, INR Indian grouping example (`₹1,23,456`), cadence, quiet hours, `GMAIL_ENABLED` status explanation, memory notes preview, and data-control placeholders.
4. **CSP-Safe JavaScript (`static/js/app.js`, `static/js/charts.js`):**
   - Zero inline `<script>` execution or `onclick=` handlers; chart payloads serialized via Django's `json_script`.

## How to Run It
```powershell
.\venv\Scripts\Activate.ps1
python manage.py runserver
```
Open `http://127.0.0.1:8000/` and navigate between `Home`, `Ledger`, `Check`, `Budget`, `Report`, `Onboarding`, and `Settings`.

## How to Test It
All automated and visual checks passed after the final edit:
- `.\venv\Scripts\ruff.exe check .` -> `All checks passed!`
- `.\venv\Scripts\ruff.exe format --check .` -> `71 files already formatted`
- `.\venv\Scripts\python.exe manage.py check` -> `System check identified no issues (0 silenced).`
- `.\venv\Scripts\pytest.exe` -> `13 passed` (`tests/test_smoke.py`, `tests/test_engine_boundary.py`, `tests/test_skin.py`, verifying `AI_ENABLED=false`, `GMAIL_ENABLED=false`, INR grouping, allocation math, HTMX partials, zero CDN links, zero inline handlers, zero gradients).
- `.\venv\Scripts\pip-audit.exe` -> `No known vulnerabilities found`.
- Browser verification in Chrome at `360px`, `768px`, and `1280px` widths across Dashboard, Regret Ledger (including `?empty=1`), Onboarding, Commitment Detail, Queue, Allocation, Monthly Report, and Settings: zero console errors, zero failed asset requests, working HTMX/steppers/sliders/charts, and 6 initial visual polish items fixed and re-verified cleanly.

## What Remains Open
- **Gate 1 approval:** Waiting for user review of the visual look and feel before merging `phase/1-design-skin` into `main` and tagging `v0.1`.
- **Phase 2:** Real database models, Google OAuth sign-in (`django-allauth` + DEBUG-only dev login), wired onboarding, wired settings, and delete-my-data.
