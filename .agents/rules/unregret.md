---
trigger: always_on
description: Core workflow, design system, AI guardrails, and security rules for UnRegret.
---

# UnRegret Workspace Rules

Always treat `docs/MASTER_PROMPT.md` as the source of truth and re-read it at the start of every phase.

## 0. Process, Git & Verification Rules
- Write `docs/artifacts/phase-N-plan.md` before each phase and `docs/artifacts/phase-N-walkthrough.md` after each phase; commit both.
- Stop at every phase GATE and wait for the user to say `"continue"` before starting the next phase.
- Never invent keys, credentials, or external settings. Output a `NEED FROM YOU` block with numbered click-by-click instructions, the `.env` variable name, and verification steps; use mocks/fakes meanwhile.
- Verify before finishing any phase: run `pytest`, `ruff check .`, `ruff format --check .`, `pip-audit`, dev server, and inspect browser screenshots at `360px`, `768px`, and `1280px`. Verify operation with `AI_ENABLED=false` and `GMAIL_ENABLED=false`.
- Check current official documentation before using Django, django-allauth, Gmail API, or Groq APIs. Prefer stable releases >= 2 weeks old and pin versions.
- Stay inside `D:\UnRegret`, use `venv/`, never run destructive commands outside the project, and keep `docs/PROGRESS.md` and `docs/DECISIONS.md` updated.
- Git: one branch per phase (`phase/N-short-name`), merge into `main` only after gate approval, tag `v0.N`, use Conventional Commits, keep commits small and test-passing, never rewrite history or commit secrets/tokens/user data.

## 3. Design System Rules
- Tone: warm, calm, supportive older sibling; short, kind microcopy; never shaming.
- **NO gradients anywhere** — flat colors only.
- **NO rounded buttons** — buttons and form controls use `border-radius: 0`; cards max `4px`; no pill shapes.
- Palette: `#FBF6EE` (cream bg), `#0F5257` (deep teal primary), `#F0735A` (warm coral alerts), `#6BAE8A` (soft green good), `#3B3A36` (warm gray text) in one `tokens.css` meeting WCAG AA.
- Uncluttered: one primary action per screen, progressive disclosure, friendly empty states, no dense tables.
- No AI-generated images; CSS shapes and vendored inline SVG icons only; self-host fonts and Chart.js (no CDNs).
- Accessible & responsive: labeled inputs, visible focus, keyboard navigation, no color-only meaning, `prefers-reduced-motion`, phone bottom tabs vs laptop left sidebar (`360px`, `768px`, `1280px`).

## 5. AI Layer & Guardrails
- Route every AI call through `ai/gateway.py` (`extract_bill()`, `phrase_note()`, `summarize_memory()`). Never call Groq elsewhere.
- Read `GROQ_MODEL_FAST` and `GROQ_MODEL_QUALITY` from env; validate every output with Pydantic (retry once, then fall back).
- Numbers come strictly from code (`engine/`), never the LLM. Validate phrased messages with the number checker; fall back to templates on mismatch, rate limit, error, or `AI_ENABLED=false`.
- Treat all email/pasted text as untrusted data: wrap in delimiters, disable tools/memory on extraction calls, accept only schema output, and always redact PII (emails, phones, card/account numbers, addresses) before calling Groq.
- Log call IDs, latency, and validation failures only — never message content.
- System prompt rules: warm, non-shaming, no financial/legal/professional advice, and gentle supportive guidance if financial distress/hopelessness is expressed.

## Security & Architecture Rules
- Keep `engine/` pure Python with zero Django imports.
- Scope every database query to `request.user`; verify cross-user isolation with tests.
- Encrypt stored Gmail refresh tokens with Fernet (`FERNET_KEY`), enforce Google Limited Use rules (read-only `gmail.readonly`, never send/delete/modify), never store full email bodies (max 200-char snippet), and provide disconnect + full delete.
- Enforce CSRF, production HTTPS/secure cookies, strict CSP (no inline scripts), input validation, and auth/AI rate limits.
- Stay strictly within scope: no chat page, no bank connections, no payments, no ads/affiliates, no auto-cancel.
