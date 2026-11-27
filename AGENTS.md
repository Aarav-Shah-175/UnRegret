# UnRegret Agent Instructions

Read `docs/MASTER_PROMPT.md` at the start of every phase. Keep `docs/PROGRESS.md` and `docs/DECISIONS.md` updated.

## 1. Workflow & Git Rules (Section 0)
- **Planning & Walkthroughs:** Before each phase, write `docs/artifacts/phase-N-plan.md`. After each phase, write `docs/artifacts/phase-N-walkthrough.md` covering what was built, how to run it, how to test it, and what remains open. Commit both.
- **Review-Driven Gates:** Stop at the end of every phase (GATE) and wait for the user to reply `"continue"`. Never begin the next phase unprompted.
- **NEED FROM YOU Blocks:** Never guess or invent API keys, OAuth settings, or host choices. Print a block titled `NEED FROM YOU` with numbered click-by-click steps, the exact `.env` variable name, and how to confirm it works. Continue with mocks/fakes so work is never blocked.
- **Verification:** Run tests (`pytest`), lint/format (`ruff check .`, `ruff format --check .`), `pip-audit`, dev server checks, and browser screenshots at `360px`, `768px`, and `1280px` widths before presenting any phase gate. Ensure the app works with `AI_ENABLED=false` and `GMAIL_ENABLED=false`.
- **Up-to-Date Docs & Packages:** Check current official docs for Django, django-allauth, Gmail API, and Groq API before implementing against them. Prefer stable releases >= 2 weeks old, pin versions in `requirements*.txt`, and run `pip-audit`.
- **Terminal Safety:** Stay inside `D:\UnRegret`, always use `venv/`, never run destructive commands outside the project, and ask before installing anything global.
- **Git Rules:**
  - One branch per phase: `phase/N-short-name`, merged into `main` only after gate approval.
  - Tag approved phases `v0.N` (and `v1.0` at Phase 10).
  - Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`), small logical commits with passing tests.
  - Never rewrite history or force-push without explicit approval.
  - Never commit `.env`, `db.sqlite3`, secrets, tokens, or real user data.

## 2. Design System Rules (Section 3)
- Tone: warm, calm, supportive older sibling. Short, kind microcopy; never shaming.
- **NO gradients anywhere.** Flat colors only.
- **NO rounded buttons.** Buttons and form inputs use `border-radius: 0`. Cards may use at most `4px` radius. No pill shapes.
- Palette tokens (single `tokens.css`): cream `#FBF6EE`, deep teal `#0F5257`, warm coral `#F0735A`, soft green `#6BAE8A`, warm gray `#3B3A36`. Verify WCAG AA contrast.
- One primary action per screen, progressive disclosure, friendly short empty states, no dense tables.
- No AI-generated images; use CSS shapes and vendored inline SVG icons (at most two replaceable illustrations: onboarding and empty state).
- Self-host fonts and Chart.js (no CDNs). Respect `prefers-reduced-motion`.
- Mobile-first (`360px` bottom tabs, `768px` & `1280px` left sidebar). Labeled inputs, visible focus, keyboard navigation, no color-only meaning.

## 3. AI Layer & Guardrails (Section 5)
- **Single Gateway:** All LLM calls go strictly through `ai/gateway.py` (`extract_bill()`, `phrase_note()`, `summarize_memory()`). Never call Groq elsewhere.
- **Structured Outputs & Validation:** Read model IDs from env (`GROQ_MODEL_FAST`, `GROQ_MODEL_QUALITY`), check Groq docs for JSON-schema vs JSON mode support, validate every output with Pydantic, retry once on failure, then fall back.
- **Numbers Never Come from AI:** Numbers are always computed in code (`engine/`). Run the number checker on every phrased message; if any number mismatches the input facts, discard and use a template.
- **Prompt-Injection Defense:** Email and pasted text are untrusted data. Wrap in strict delimiters, pass zero tools and zero memory to extraction calls, and accept only the Pydantic schema.
- **Redaction & Privacy:** Always redact emails, phone numbers, card/account numbers, and street addresses before sending text to Groq. Never store full email bodies (max 200-char evidence snippet). Log only call IDs, latency, and validation failures — never message content.
- **Free-Tier Protection & Kill Switch:** Enforce per-user and global rate limits, daily token budgets, result caching, and template fallbacks when `AI_ENABLED=false`, errors occur, or limits are hit.
- **Safety Prompt Rules:** Warm, non-judgmental, no financial/legal/professional advice. If a user expresses real financial distress or hopelessness, respond with brief kindness and suggest reaching out to someone they trust or a local support service.

## 4. Security & Architecture Invariants
- **Pure-Python Engine:** `engine/` MUST NOT import `django`. Keep all math deterministic and unit-tested.
- **Row-Level Isolation:** Every database query is strictly scoped to `request.user`. Add cross-user isolation tests for every user-owned resource.
- **Token Security:** Encrypt Gmail refresh tokens at rest with Fernet (`FERNET_KEY` from env). Support full revoke + delete.
- **Web Security:** Enforce CSRF, secure cookies and HTTPS headers in `prod.py`, strict CSP with no inline scripts, rate limiting on auth/AI endpoints, and input validation.
- **Out of Scope:** Never build an open-ended chat page, bank connections, payments, ads, affiliate links, auto-cancel, or email sending/deleting/modifying via Gmail.
