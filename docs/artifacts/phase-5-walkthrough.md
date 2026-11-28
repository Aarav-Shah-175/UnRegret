# Phase 5 Walkthrough: Groq Integration and Persistent Memory

**Branch:** `phase/5-groq-memory`
**Plan:** [phase-5-plan.md](./phase-5-plan.md)

## What Was Built

### 1. Groq Gateway & Safety Guardrails (`ai/`)
- **Package pinned:** `groq==1.7.0` (`2026-08-26`, `pip-audit` clean).
- **Single SDK Boundary (`ai/gateway.py` + `tests/test_ai_boundary.py`):**
  - Strictly the only file in the codebase allowed to import `groq`.
  - Exposes `extract_bill()`, `phrase_note()`, and `summarize_memory()`, reading `GROQ_MODEL_FAST` and `GROQ_MODEL_QUALITY` from env.
  - Selects strict `json_schema` mode for Groq models supporting constrained decoding (`openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `meta-llama/llama-4-scout-17b-16e-instruct`, `meta-llama/llama-4-maverick-17b-128e-instruct`, `moonshotai/kimi-k2-instruct`) and `json_object` mode otherwise, and sets `max_completion_tokens >= 2048` + `reasoning_effort="low"` for reasoning models (`openai/gpt-oss-*`).
  - Validates every AI response against Pydantic schemas (`ai/schemas.py`), retries once on failure, and falls back to rules/templates on error, rate limit, or when `AI_ENABLED=false`.
  - Wraps untrusted text in `<UNTRUSTED_BILL_TEXT>...</UNTRUSTED_BILL_TEXT>` delimiters, passes zero tools and zero user memory to `extract_bill()`, logs call metadata only (never prompt or message text), and returns calm support resources if distress keywords appear.
- **PII Redaction (`ai/redaction.py`):** Strips emails, phones (`+91`, international, US — ordered cleanly before card regex so `+` never lingers), UPI handles, masked/12–19 digit card/account numbers, and street addresses, and caps stored evidence snippets at `200` chars (`make_evidence_snippet`).
- **Numeric Fact Guard (`ai/number_checker.py`):** Verifies every number in phrased buddy notes against code-computed `facts`; discards any mismatch and falls back to templates.
- **Rules-First Parser (`ai/rules_parser.py`) & Free-Tier Limits (`ai/rate_limit.py`):** High-confidence rules extraction avoids redundant API calls, injection lines are dropped deterministically, and cache-backed per-user RPM/daily caps + global token budgets + hashed response cache guard free-tier quotas.

### 2. Golden Evaluation Suite (`tests/golden/` + `ai/eval.py`)
- Built 55 curated receipts/bills (`tests/golden/receipts.json`) covering INR SMS/invoices, global currencies (`USD`, `EUR`, `GBP`), messy partial snippets, PII redaction, and prompt-injection payloads.
- Running `.\venv\Scripts\python.exe -m ai.eval`: **55 samples | Field accuracy: 100.0% | PII leaks: 0 | Injection breaches: 0**.

### 3. Check-These Queue, Paste Receipt & Editable Memory UI (`ai/`, `ledger/`, `templates/`)
- **`/check/` (`ai/queue.html`) & `POST /check/paste/`:** Paste SMS/receipt text -> redact PII -> rules + gateway extraction -> create unconfirmed draft (`confirmed=False`, `evidence_snippet <= 200` chars). Supports **Confirm** (prompts recurring items for monthly promise goal), **Edit**, and **Not mine** (`HTMX` dismiss).
- **`/memory/` (`ai/memory.html`):** `"What I remember about you"` page allowing users to view, add, inline-edit, delete `MemoryNote` records (`redact_pii` enforced on save), and click **Refresh summary** to update their rolling `MemoryNote(kind="summary")` via token-budgeted `assemble_user_context()` (`ai/memory.py`).
- **Wired Scoped Buddy Questions (`/ledger/<pk>/note-reply/`):** Routes through `ai.gateway.phrase_note()` with fallback templates when `AI_ENABLED=false`.

### 4. Tests Added
- `tests/test_ai_boundary.py`: AST guard ensuring zero `groq` imports outside `ai/gateway.py`.
- `tests/test_ai_gateway.py`: Unit tests for PII redaction (`[PHONE_REDACTED]`), number checker mismatch rejection, Groq capability detection, strict schema rules, retry-once + fallback + non-logging, rate limit cutoffs, memory assembly/summarization, and the 55-sample golden accuracy gate.
- `tests/test_phase5_flows.py`: Integration tests for unconfirmed pasted receipts, PII stripping in DB, Confirm -> promise flow, Edit, Not mine HTMX dismiss, Memory CRUD + summarization, mocked Groq note replies, and 404 cross-user isolation across all `/check/*` and `/memory/*` endpoints.

## Verification Results
- `.\venv\Scripts\pre-commit.exe run --all-files`, `.\venv\Scripts\ruff.exe check .`, `.\venv\Scripts\ruff.exe format --check .`, `manage.py check`, `makemigrations --check --dry-run` -> clean.
- `.\venv\Scripts\pytest.exe` -> **65 passed** (`AI_ENABLED=false` and `GMAIL_ENABLED=false` verified).
- `.\venv\Scripts\pip-audit.exe` -> zero known vulnerabilities found (`groq==1.7.0`).
- Live Chrome QA across `/check/` and `/memory/` at `360px`, `768px`, and `1280px` widths -> zero console errors, `[PHONE_REDACTED]` & `[EMAIL_REDACTED]` verified cleanly, zero clipping or overflow.

## Still Open (Phase 6+)
- **Phase 6:** Feature-flagged `GMAIL_ENABLED` read-only (`gmail.readonly`) OAuth incremental consent, Fernet-encrypted token storage, keyword/sender sync into `"Check these"`, expiry handling, Disconnect + Delete all Gmail-related data, and Limited Use disclosures.
