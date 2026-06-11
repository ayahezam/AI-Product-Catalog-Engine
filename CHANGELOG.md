# ExportConnect AI Engine — Project Changelog

> This file tracks every change made to the codebase: what was done, why, and what errors were found or fixed.
> Updated every session. Most recent entry at the top.

---

## Session: 2026-06-11

### 🔍 FULL PROJECT AUDIT (Pre-fix baseline)

**What we found:**
- 3 modules implemented: Catalogue Generation, Vision/Extraction, NLP/Translation — all unified under one FastAPI app (`main.py`)
- Branch situation: all real work is on `developemntpartailmerge`; `origin/main` is 22+ commits behind (only initial commit)
- `core/` directory is completely empty (auth/, schemas/, tasks/ are blank)
- Company route is commented out in `main.py`

**Bugs discovered during audit:**

| # | Severity | File | Description |
|---|----------|------|-------------|
| B1 | 🔴 Critical | `modules/catalogue/api/routes/generation.py:395` | Wrong import: `translator.translate_text` → file does not exist → `ModuleNotFoundError` on every `/preview-translations` call |
| B2 | 🟠 High | `main.py:16` | `sys.path.append` hack adds `modules/catalogue` to path; causes short-form imports (`from services.xxx`) inside catalogue tasks/services instead of proper absolute paths |
| B3 | 🟠 High | `modules/nlp/services/translation.py:377-409` | Double `except Exception` in `call_gemini()` — broad catch before specific `httpx.HTTPStatusError` handler → retry logic for 429/503 is dead code, never runs |
| B4 | 🟡 Medium | `modules/vision/api/routes.py:58` | In-memory image session cache (`_IMAGE_CACHE`) is not thread-safe across multiple uvicorn workers |
| B5 | 🟡 Medium | `logs/rag_evaluation.json` | RAG MRR = 0.333, "Incoterms FOB" retrieved wrong docs, "EU Green Claims" returned nothing |
| B6 | 🟡 Low | `modules/nlp/services/translation.py:274-297` | Paid API (Anthropic/OpenAI) block is a placeholder — raises `NotImplementedError` |
| B7 | 🟢 Low | `main.py:45-55` | OpenTelemetry version mismatch warning on startup (handled gracefully) |

---

## Fixes Applied This Session

### FIX 1 — Bug B1: Broken import in `/preview-translations` *(Step 1)*

**File changed:** `modules/catalogue/api/routes/generation.py`

**Why:** The function `preview_translations` at line ~395 imported from a non-existent module `modules.nlp.services.translator` and called a non-existent function `translate_text`. This caused `ModuleNotFoundError` on every call to `/api/v1/catalogue/preview-translations`.

**What changed:**
- Import: `from modules.nlp.services.translator import translate_text` → `from modules.nlp.services.translation import translate_single_field`
- Call site: `await translate_text(source_text, body.target_lang)` → `result = await translate_single_field(text=source_text, target_lang_code=body.target_lang, source_lang_code="fr")` + extract `result["value"]`
- Added `field_type` mapping per field to improve translation quality (product name, description, etc.)

---

### FIX 2 — Bug B3: Dead retry logic in `call_gemini()` *(Step 2)*

**File changed:** `modules/nlp/services/translation.py`

**Why:** Python evaluates `except` clauses in order and stops at the first match. A broad `except Exception` appeared before `except httpx.HTTPStatusError`, making the HTTP-specific handler unreachable dead code. This meant 429 (rate limit) and 503 (service unavailable) errors from Gemini API were never retried — the fallback chain would trigger immediately for transient errors that should have been retried.

**What changed:**
- Reordered exception handlers: `httpx.HTTPStatusError` now appears BEFORE broad `except Exception`
- Removed the duplicate second `except Exception` block
- Result: exactly two `except` blocks in `call_gemini()`, specific before broad

---

### FIX 3 — Bug B2: sys.path.append hack + broken relative imports *(Step 3)*

**Files changed:** `main.py` + multiple files inside `modules/catalogue/`

**Why:** `main.py` added `modules/catalogue` to `sys.path` as a workaround so that files inside `modules/catalogue/tasks/` and `modules/catalogue/services/` could use short-form imports like `from services.ai.nlp_engine import ...`. This breaks IDE navigation, breaks tests run from any other directory, and makes the import graph invisible to Python tooling.

**What changed:**
- Audited all files under `modules/catalogue/` for short-form imports
- Rewrote all imports to use full absolute paths (`from modules.catalogue.services.xxx import ...`)
- Added missing `__init__.py` files where needed
- Removed the `sys.path.append` line from `main.py`

**Files with import changes:**
*(populated during fix — see below)*

---

## Next Steps / Open Issues

- [x] Step 4: Run end-to-end smoke test (Passed 100%)
- [x] Step 5: Architecture review (monolith vs microservices, Celery fallback, core/ directory) (Completed, verdict to retain monolith and Celery, delete core)
- [ ] Auth: `core/auth/` is empty — no user authentication exists
- [ ] Company route is commented out in `main.py` — needs restoration
- [ ] RAG evaluation only 3 queries, MRR = 0.333 — knowledge base needs expansion
- [ ] `/api/v1/vision/debug/env` exposes API key metadata — must be protected before production
- [x] `pipeline/` deprecated Flask app is still tracked in git — should be archived (Deleted)
- [ ] Paid API placeholder in translation.py — implement when sponsor keys arrive
- [ ] `origin/main` needs to be updated to reflect actual working state

---

### STEP 5 — Architecture Review & Codebase Cleanup

**Architecture Review Verdicts:**
1. **Monolith vs Microservices:** **Retained Monolith**. The `catalogue` module calls `nlp` and `vision` via direct function calls. Splitting adds HTTP overhead and deployment complexity with zero benefit for the current scale. Strict one-directional dependency rule must be maintained.
2. **The `core/` Directory:** **Deleted**. The models inside were incomplete stubs that copied the live models in `modules/catalogue/models/`. Leaving them creates confusion and risks SQLAlchemy mapper conflicts.
3. **Celery + Inline Fallback Pattern:** **Retained Both**. The adapter pattern in `pipeline.py` is sound. Inline mode is great for dev without Redis, while Celery handles production concurrency safely.
4. **Overall:** Solid foundation. Housekeeping cleanup was required.

**Cleanup Actions Executed:**
- **Task A (Pipeline):** Deleted `pipeline/` (19 legacy Flask files) to remove deprecated code.
- **Task B (Aya Feature):** Deleted `aya-feature/` (12 unintegrated AI prototype scripts and images).
- **Task C (Core):** Deleted the empty and stub-filled `core/` directory (5 files).
- **Task D (Scratch Files):** Moved 7 debug/scratch files out of the root directory into `scratch/`, untracked them, and added `scratch/` to `.gitignore`.
- **Task E (Verification):** Ran `scratch/smoke_test.py` to ensure the API still functions correctly. All 6 steps passed.
