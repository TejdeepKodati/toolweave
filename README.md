# ToolWeave

**Inspectable Stateful Tool-Calling Agent Runtime with Typed Structured Outputs, Hybrid RAG & Persistent SQL Memory.**

ToolWeave is a full-stack developer workbench built with **Python 3.12 + FastAPI + Pydantic v2 + SQLite (WAL + FTS5) + NumPy** and a **React + TypeScript + Tailwind CSS** studio interface. Every conversational turn records a complete, auditable execution trace across persistent SQL memory mutations, read-only SQL catalog inspections, sandboxed AST arithmetic checks, hybrid dense/lexical RAG chunk citations, and validated Pydantic v2 output contracts.

---

## Architecture Overview

```text
+-------------------------------------------------------------------+
| React + TypeScript Studio UI (Vite / Tailwind)                    |
|  - Left 64px Icon Rail (Studio, Memory Bank, RAG Corpus, Schemas) |
|  - Center Thread (Multi-turn context, clickable [chunk_id] pills) |
|  - Right 440px Inspector (Trace, SQL Memory, Citations, JSON)     |
+----------------------------------+--------------------------------+
                                   | /api/* (Vite proxy -> :8000 | Vercel rewrite)
                                   v
+-------------------------------------------------------------------+
| FastAPI Serverless-Compatible Runtime (api/index.py)              |
|  - Dual Orchestrator (backend/agent.py + backend/llm_client.py):  |
|      1. Local Deterministic Planner (zero-key default)            |
|      2. Live LLM Provider (OpenAI-compatible / Gemini via BYOK)   |
+----------------------------------+--------------------------------+
                                   | Strict Pydantic Tool Dispatcher
                                   v
+-------------------------------------------------------------------+
| Typed Tools (backend/tools.py) & SQLite Storage (backend/db.py)   |
|  - memory_recall / memory_upsert (fact superseding history)       |
|  - rag_search_knowledge (NumPy cosine + FTS5 BM25 via RRF k=60)   |
|  - sql_inspect_catalog (allowlisted SELECT guard -> BLOCKED/PASS) |
|  - safe_math_eval (AST whitelist sandbox)                         |
|  - emit_structured_output (Pydantic v2 + automatic repair pass)   |
+-------------------------------------------------------------------+
```

---

## Typed Tool Contracts

| Tool | Input Model | Safety & Validation Guarantees |
| --- | --- | --- |
| `memory_recall` | `MemoryRecallInput` | Scopes reads strictly by `session_id`; supports filtering by category (`preference`, `constraint`, `goal`, `stack`, `budget`). |
| `memory_upsert` | `MemoryUpsertInput` | Normalizes `fact_key` and resolves conflicts by marking prior active facts `superseded` before inserting the updated active fact. |
| `rag_search_knowledge` | `RagSearchInput` | Combines 256-dim L2-normalized NumPy dense cosine similarity with SQLite FTS5 BM25 ranking using Reciprocal Rank Fusion (`k=60`). |
| `sql_inspect_catalog` | `SqlInspectInput` | Single-statement `SELECT` parser rejecting comments, semicolons, `INSERT/UPDATE/DELETE/DROP/ALTER/ATTACH/PRAGMA/UNION`, and non-allowlisted tables. |
| `safe_math_eval` | `SafeMathInput` | Evaluates arithmetic via `ast.parse(..., mode="eval")` allowing only `+`, `-`, `*`, `/`, `//`, `%`, `**` (bounded), `round`, `min`, `max`, `abs`. |
| `emit_structured_output` | `EmitStructuredInput` | Validates against `ActionPlanContract`, `ComparisonMatrixContract`, or `TechnicalBriefContract`; runs bounded repair on `ValidationError` (`PASS` / `REPAIRED` / `FAILED`). |

---

## Persistent SQL Memory & Conflict Resolution

Instead of appending contradictory facts blindly into a growing chat history, ToolWeave stores structured facts in `memory_facts`:

- Every fact carries `(session_id, category, fact_key, fact_value, confidence, status, source_turn, updated_at)`.
- When `memory_upsert` receives a new value for an existing active `(session_id, fact_key)` pair (for example, reducing `monthly_budget_usd` from `$500/month` to `$250/month` or switching `cache_backend` from `Redis` to `Valkey`), the previous active row is transitioned to `status = 'superseded'` and the replacement row is inserted as `status = 'active'`.
- Both the `SQL Memory` inspector tab and the `Memory Bank` view display active constraints alongside superseded historical rows for complete multi-turn auditability.

---

## Dual Runtime Mode (Honest Execution Transparency)

ToolWeave displays its active execution mode transparently in the Studio header and every assistant message:

1. **Local Deterministic Planner** (Default when no API key is configured): Parses prompts into typed constraints, invokes all Python tools directly against SQLite, executes hybrid RRF retrieval across 18 technical documents (76 overlapping chunks), enforces SQL and AST guards, and validates/repairs structured contracts.
2. **Live LLM Provider** (When `OPENAI_API_KEY` / `GEMINI_API_KEY` env var or session BYOK header `X-LLM-Api-Key` is provided): Executes a multi-step function-calling loop via `httpx` against OpenAI-compatible or Google Gemini endpoints backed by the exact same Pydantic tool suite.

---

## Quick Start (Local Development)

### 1. Backend Setup

```bash
pip install -r requirements.txt
uvicorn api.index:app --reload --port 8000
```

### 2. Frontend Setup

```bash
npm install
npm run dev
```

Open `http://localhost:5173`. Vite automatically proxies `/api/*` requests to `http://127.0.0.1:8000`.

---

## Running Tests & Production Build

```bash
# Run backend unit & integration suite
python -m pytest -v

# Typecheck and build production frontend bundle
npm run build
```

---

## Docker Deployment

```bash
docker compose up --build
```

The production image compiles the Vite frontend, installs Python 3.12 dependencies, persists SQLite data in the `toolweave_data` volume (`/app/data/toolweave.db`), and serves both the API and static UI at `http://localhost:8000`.

---

## Vercel & PostgreSQL Production Notes

- **Vercel Serverless**: `vercel.json` builds `dist/` and routes `/api/(.*)` to `api/index.py`. When `VERCEL` is detected or the working directory is read-only, `backend/config.py` automatically places SQLite in `/tmp/toolweave.db`.
- **PostgreSQL Migration**: Production DDL for PostgreSQL (including `JSONB` trace columns and `TSVECTOR` GIN indexes for RAG search) is included at [sql/postgres_schema.sql](sql/postgres_schema.sql).
