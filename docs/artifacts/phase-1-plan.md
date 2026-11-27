# Phase 1 Implementation Plan: Design System and Clickable Skin

**Branch:** `phase/1-design-skin`
**Target tag upon approval:** `v0.1`
**Prerequisites:** Gate 0 approved (`v0.0` tagged on `main`).

## Goal
Build UnRegret's strict flat, warm-companion design system and clickable multi-screen UI powered entirely by realistic sample data (no database models, no real auth, no real AI/Gmail calls yet). Verify responsive behavior, WCAG AA contrast, zero inline JS, and layout polish across `360px`, `768px`, and `1280px` widths before building real backend logic in Phase 2+.

## Design Constraints & Modern Web Guidance
- **Tone:** Warm, calm, supportive older sibling. Short, encouraging microcopy; never shaming; clear "Guidance only — not financial, legal, or professional advice" footer.
- **Geometry:** Zero gradients anywhere (flat colors only). Buttons, inputs, badges, and chips use `border-radius: 0` (square). Cards use at most `4px` radius (`--radius-card: 4px`). Zero pill shapes.
- **Palette (`static/css/tokens.css`):**
  - Cream background: `#FBF6EE`
  - Deep teal primary: `#0F5257`
  - Warm coral alerts/deadlines: `#F0735A` (paired with accessible `#3B3A36` ink or tint `#FCE7E2` / deep coral ink for WCAG AA text)
  - Soft green good outcomes: `#6BAE8A` (paired with `#3B3A36` ink or tint `#E4F1E9` / deep green ink for WCAG AA text)
  - Warm gray text: `#3B3A36`
  - Never communicate status by color alone: pair every badge/status with icon + label.
- **Self-Hosted Assets (no CDNs, releases >= 2 weeks old):**
  - `DM Sans` WOFF2 font files (`@fontsource/dm-sans@5.3.0`, weights 400, 500, 700, Latin subset) in `static/fonts/`
  - `htmx.min.js` (`htmx.org@2.0.11`) in `static/vendor/`
  - `chart.umd.min.js` (`chart.js@4.6.1`) in `static/vendor/`
  - Vendored Lucide inline SVG icons (`lucide-static@1.73.0`) via reusable template partial `templates/partials/icon.html`
- **Accessibility & CSP:**
  - Single semantic `<nav aria-label="Primary">` adapting from fixed mobile bottom tab bar (`< 768px`, with `safe-area-inset-bottom` and `scroll-padding-bottom`) to fixed/sticky left sidebar (`>= 768px`).
  - Skip-to-content link, `aria-current="page"`, visible `:focus-visible` outlines, explicit `<label for>` + `aria-describedby`, `@media (prefers-reduced-motion: no-preference)` opt-in animations, `@media (forced-colors: active)` support.
  - Zero inline JS or `onclick=` handlers: all interactivity lives in `static/js/app.js` and `static/js/charts.js` reading JSON `<script type="application/json">` payloads.

## Planned Screens (Sample Data Only)
1. **Onboarding (`/skin/onboarding/`):** One-question-at-a-time clickable wizard with progress bar, "Not now" skip, one-line reason per question: Role -> Monthly Budget + quick chips -> Goals (multi-select) -> Check-in cadence + quiet hours + 18+ confirmation. Includes replaceable CSS/SVG geometric illustration.
2. **Dashboard (`/` or `/skin/dashboard/`):** Friendly greeting, quick one-tap check-in card (HTMX partial swap), upcoming 30-day payments list, active regret-window alert card, and quick link to "Check these".
3. **Regret Ledger (`/skin/ledger/`):** Core identity screen listing every commitment as a card with promise-vs-actual progress bar, deadline chip, status, verdict (`Worth it` / `Okay` / `Regret`), category/status filter chips, and an accessible empty-state preview (with replaceable CSS/SVG illustration).
4. **Commitment Detail (`/skin/ledger/<slug>/`):** Promise vs actual tracker with live `-`/`+` stepper, template "Note from your buddy" + tap replies + item-scoped single-question "Ask about this" box (explicitly not a chat thread), and renewal recommendation (`Renew / Downgrade / Pause / Cancel`) with concrete steps.
5. **"Check These" Review Queue (`/skin/queue/`):** Detected sample bills/receipts with `Confirm` / `Edit` / `Not mine` HTMX/inline card actions plus a "Paste a receipt or bill" sample drawer/panel.
6. **Allocation (`/skin/allocation/`):** "Where is my money best spent" with 1–5 heart/chip preference weights (`p`), live range sliders per item, instant formula `(p * (0.5 + w)) / sum` capped at real cost, leftover amount, flat segmented ratio bar, and one-line explanations.
7. **Monthly Report (`/skin/report/`):** Chart.js `Promised vs Actual` bar chart and `Budget vs Spent` bar chart using flat palette tokens + accessible semantic tables, ratio bar, end-of-month stepper/verdict inputs, buddy summary, and `@media print` CSS.
8. **Settings (`/skin/settings/`):** Role, monthly budget, currency/locale (demonstrating INR `₹1,23,456` formatting), check-in frequency, quiet hours, "Ask me less", Gmail status preview (respecting `GMAIL_ENABLED`), memory preview, and delete-my-data preview.

## Verification Plan
1. Keep Phase 0 `/health/` route working alongside clickable skin routes; preserve `AI_ENABLED=false` and `GMAIL_ENABLED=false` defaults.
2. Verify WCAG AA contrast on all token pairs and zero inline scripts/gradients/pill shapes.
3. Add Django test coverage for all Phase 1 routes, HTMX partials, sample data rendering, and `AI_ENABLED=false`/`GMAIL_ENABLED=false`.
4. Run `ruff check .`, `ruff format --check .`, `python manage.py check`, `pytest`, `pip-audit`, and `pre-commit run --all-files`.
5. Capture and visually inspect Chrome screenshots across key screens at `360px`, `768px`, and `1280px` widths, checking mobile bottom tab bar vs laptop left sidebar, zero console errors, zero horizontal overflow, and Chart.js rendering.
