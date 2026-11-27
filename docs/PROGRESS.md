# UnRegret Progress

## Current Status
- **Active Phase:** Phase 0 — Setup and rules (awaiting Gate 0 review)
- **Active Branch:** `phase/0-setup`

## Completed
- [x] **Phase 0:**
  - Verified Python `3.12.10` and Git `2.56.1`.
  - Set `main` branch and committed `.gitignore` before project commits.
  - Saved [MASTER_PROMPT.md](./MASTER_PROMPT.md) and wrote [phase-0-plan.md](./artifacts/phase-0-plan.md).
  - Created `venv/` with pinned dependencies >= 2 weeks old; verified `pip-audit` clean.
  - Scaffolded Django project `config/` with split settings (`base`, `dev`, `prod`), `APP_NAME`, `AI_ENABLED`, and `GMAIL_ENABLED` flags.
  - Created Django apps (`accounts`, `ledger`, `ai`, `gmail_sync`, `reports`, `notifications`) and pure-Python `engine/`.
  - Wrote [SPEC.md](./SPEC.md), [DECISIONS.md](./DECISIONS.md), root [AGENTS.md](../AGENTS.md), and Antigravity rule [.agents/rules/unregret.md](../.agents/rules/unregret.md).
  - Configured `ruff`, `pytest`, `.pre-commit-config.yaml`, and GitHub Actions CI (`.github/workflows/ci.yml`).
  - Verified `pip-audit`, `ruff`, `manage.py check`, `pytest` (`8 passed`), and Chrome screenshots at `360px`, `768px`, and `1280px` with zero console errors.
  - Wrote [phase-0-walkthrough.md](./artifacts/phase-0-walkthrough.md).

## Next Up
- Merge `phase/0-setup` into `main` and tag `v0.0` once Gate 0 is approved.
- **Phase 1:** Design system (`tokens.css`, base phone/laptop layout, components) and clickable skin with sample data across all core screens, verified at `360px`, `768px`, and `1280px`.
