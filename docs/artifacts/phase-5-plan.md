# Phase 5 Implementation Plan: Groq Integration and Persistent Memory

**Branch:** `phase/5-groq-memory`
**Target tag upon approval:** `v0.5`
**Prerequisites:** Gate 4 approved (`v0.4` merged to `main` and tagged).
**Official Groq SDK Verified:** `groq==1.7.0` (released `2026-08-26`, > 2 weeks old, `pip-audit` clean).
**Groq Structured Output Capabilities Checked:** Strict `json_schema` mode supported on models such as `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `meta-llama/llama-4-scout-17b-16e-instruct`, `meta-llama/llama-4-maverick-17b-128e-instruct`, `moonshotai/kimi-k2-instruct`; `json_object` mode used automatically on other models such as `llama-3.1-8b-instant` and `llama-3.3-70b-versatile`.

## Goal
Integrate the Groq free-tier API strictly behind `ai/gateway.py` with PII redaction, Pydantic structured validation, retry-once + fallback safety, number checking, per-user/global rate limits and daily token budgets, prompt-injection delimiters, a 50+ sample golden evaluation suite, a working `"Check these"` + `"Paste a receipt"` queue, and editable per-user memory (`"What I remember about you"`). Every flow must stay 100% usable when `AI_ENABLED=false`.

## Architecture & Scope

### 1. AI Guardrails & Gateway (`ai/`)
- `ai/redaction.py`:
  - `redact_pii(text)` strips emails, phone numbers, card/account numbers, UPI handles, and street addresses before anything leaves the server.
  - `make_evidence_snippet(text, max_len=200)` creates <=200-char redacted snippets (full receipt/email bodies are never stored).
- `ai/number_checker.py`:
  - `verify_numbers_against_facts(text, facts)` ensures every number in a phrased AI message matches the computed facts passed in; mismatches trigger deterministic fallback templates.
- `ai/schemas.py`:
  - Pydantic schemas `ExtractedBillSchema` (`merchant`, `amount`, `currency`, `date`, `due_or_renewal_date`, `billing_cycle`, `cancel_deadline`, `category`, `missing_fields`, `confidence`), `PhrasedNoteSchema`, `MemorySummarySchema`, plus strict JSON schema generator.
- `ai/rules_parser.py`:
  - Deterministic regex + merchant template receipt/bill parser (runs before Groq and acts as offline/fallback extractor, immune to prompt injection).
- `ai/rate_limit.py`:
  - Cache-backed per-user RPM/daily caps, global daily token budget, and redacted-request result cache.
- `ai/memory.py`:
  - Token-budgeted `assemble_user_context(user)` combining role, budget, weights, active commitments, recent check-ins, and `MemoryNote` records.
  - Idempotent `summarize_user_memory(user)` updating the user's rolling `MemoryNote(kind="summary")`.
- `ai/gateway.py` (Single LLM boundary):
  - Exclusively imports `groq` (`tests/test_ai_boundary.py` enforces zero `groq` imports elsewhere).
  - Exposes `extract_bill()`, `phrase_note()`, `summarize_memory()` reading `GROQ_MODEL_FAST` / `GROQ_MODEL_QUALITY` from env, wrapping untrusted text in delimiters, passing zero tools and zero memory to extraction calls, retrying once on Pydantic failure, logging metadata only (never content), enforcing supportive safety prompts, and falling back to templates/rules whenever `AI_ENABLED=false`, errors occur, or budgets are hit.

### 2. Evaluation (`tests/golden/` + `ai/eval.py`)
- At least 50 curated receipts/bills (INR, USD/EUR/GBP, messy partial text, PII redaction checks, and prompt-injection tests) evaluated deterministically via `python -m ai.eval` and pytest assertions.

### 3. Review Queue, Paste-a-Receipt & Memory UI (`ai/`, `ledger/`, `templates/`)
- Strictly scoped to `request.user`:
  - `GET /check/` (`ai:queue`) + `POST /check/paste/` (`ai:paste`): Paste receipt -> PII redact -> rules+AI extraction -> save `Commitment(confirmed=False, source="pasted", evidence_snippet<=200 chars)`. Nothing becomes active until Confirm.
  - `POST /check/<pk>/confirm/`, `GET/POST /check/<pk>/edit/`, `POST /check/<pk>/dismiss/`: Confirm (redirects recurring items without goals to `/ledger/<pk>/promise/`), Edit, or Not mine (deletes unconfirmed draft).
  - `GET/POST /memory/` (`ai:memory`), `POST /memory/<pk>/edit/`, `POST /memory/<pk>/delete/`, `POST /memory/summarize/`: `"What I remember about you"` editable memory screen.
  - Wire `Check` nav link in `templates/base.html` and upgrade `/ledger/<pk>/note-reply/` to route through `ai.gateway.phrase_note()` seamlessly (templates when `AI_ENABLED=false`).

## Verification Plan
1. Unit & safety tests: redaction of emails/phones/cards/addresses, number checker mismatch rejection, Pydantic retry-once + fallback, prompt-injection defense, rate limits/token budget cutoff, `groq` import isolation (`tests/test_ai_boundary.py`), mocked Groq structured output & JSON mode, and 50+ golden receipt accuracy suite (`>= 90%`).
2. Cross-user isolation tests for `/check/*` and `/memory/*` (404 across users), plus `AI_ENABLED=false` & `GMAIL_ENABLED=false` end-to-end flows.
3. Full lint/format/security (`ruff`, `pre-commit`, `manage.py check`, `pytest`, `pip-audit`) and Chrome screenshots at `360px`, `768px`, and `1280px` across `/check/` and `/memory/`.
4. Present **NEED FROM YOU** guide for `GROQ_API_KEY`, `GROQ_MODEL_FAST`, and `GROQ_MODEL_QUALITY` plus **GATE 5** walkthrough.
