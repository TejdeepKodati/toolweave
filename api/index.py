from __future__ import annotations

import sys
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

# Ensure project root is importable when Vercel loads api/index.py directly
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from backend.agent import execute_agent_turn
from backend.config import get_settings
from backend.db import (
    create_session,
    delete_memory_fact,
    get_corpus_stats,
    get_db,
    get_session,
    init_db,
    list_all_rag_chunks,
    list_memory_facts,
    list_messages,
    list_sessions,
    upsert_memory_fact,
)
from backend.schemas import (
    CONTRACT_MODELS,
    AgentRunRequest,
    AgentRunResponse,
    ContractName,
    HealthResponse,
    MemoryCreateRequest,
    MemoryFactRecord,
    MemoryUpsertOutput,
    RagCorpusResponse,
    RagDocumentGroup,
    RagSearchInput,
    SchemaContractInfo,
    SessionCreateRequest,
    SessionDetail,
    SessionSummary,
)
from backend.tools import run_rag_search


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


# Ensure DB tables and seed data exist on serverless cold start as well
init_db()

app = FastAPI(
    title="ToolWeave Agent Runtime API",
    version="1.0.0",
    description="Inspectable Stateful Tool-Calling Agent Runtime with Typed Structured Outputs, Hybrid RAG & Persistent SQL Memory.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


_CONTRACT_DESCRIPTIONS: dict[ContractName, str] = {
    "ActionPlanContract": "Phased implementation roadmap with explicit P0/P1/P2 priorities, verification gates, risks, and latency budget.",
    "ComparisonMatrixContract": "Structured multi-option tradeoff matrix scoring p99 latency, throughput RPS, pros, tradeoffs, and fit scores.",
    "TechnicalBriefContract": "Executive engineering audit brief binding claims to chunk citations, active constraints, and verified math checks.",
}


@app.get("/api/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    settings = get_settings()
    init_db(settings.db_path)
    with get_db(settings.db_path) as conn:
        doc_count, chunk_count, catalog_count = get_corpus_stats(conn)

    ephemeral = str(settings.db_path).startswith("/tmp") or "temp" in str(settings.db_path).lower()
    return HealthResponse(
        status="ok",
        runtime_mode=settings.default_runtime_label,
        db_path=str(settings.db_path),
        storage_ephemeral=ephemeral,
        corpus_documents=doc_count,
        corpus_chunks=chunk_count,
        catalog_records=catalog_count,
        supported_contracts=list(CONTRACT_MODELS.keys()),  # type: ignore[arg-type]
    )


@app.get("/api/sessions", response_model=list[SessionSummary])
def api_list_sessions() -> list[SessionSummary]:
    with get_db() as conn:
        return list_sessions(conn)


@app.post("/api/sessions", response_model=SessionSummary, status_code=201)
def api_create_session(payload: SessionCreateRequest) -> SessionSummary:
    with get_db() as conn:
        return create_session(
            conn,
            title=payload.title,
            active_schema=payload.active_schema,
        )


@app.get("/api/sessions/{session_id}", response_model=SessionDetail)
def api_get_session(session_id: str) -> SessionDetail:
    with get_db() as conn:
        session = get_session(conn, session_id)
        if session is None:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
        messages = list_messages(conn, session_id)
        facts = list_memory_facts(conn, session_id, include_superseded=True)
        return SessionDetail(session=session, messages=messages, memory_facts=facts)


@app.post("/api/agent/run", response_model=AgentRunResponse)
async def api_agent_run(
    payload: AgentRunRequest,
    x_llm_api_key: Optional[str] = Header(default=None, alias="X-LLM-Api-Key"),
    x_llm_provider: Optional[str] = Header(default=None, alias="X-LLM-Provider"),
    x_llm_model: Optional[str] = Header(default=None, alias="X-LLM-Model"),
    x_llm_base_url: Optional[str] = Header(default=None, alias="X-LLM-Base-Url"),
) -> AgentRunResponse:
    with get_db() as conn:
        return await execute_agent_turn(
            conn,
            payload,
            header_api_key=x_llm_api_key,
            header_provider=x_llm_provider,
            header_model=x_llm_model,
            header_base_url=x_llm_base_url,
        )


@app.get("/api/memory/{session_id}", response_model=list[MemoryFactRecord])
def api_get_memory(
    session_id: str,
    include_superseded: bool = Query(default=True),
) -> list[MemoryFactRecord]:
    with get_db() as conn:
        session = get_session(conn, session_id)
        if session is None:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
        return list_memory_facts(conn, session_id, include_superseded=include_superseded)


@app.post("/api/memory/{session_id}", response_model=MemoryUpsertOutput, status_code=201)
def api_upsert_memory(session_id: str, payload: MemoryCreateRequest) -> MemoryUpsertOutput:
    with get_db() as conn:
        session = get_session(conn, session_id)
        if session is None:
            raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")
        turn_num = max(1, session.message_count // 2 + 1)
        return upsert_memory_fact(
            conn,
            session_id=session_id,
            category=payload.category,
            fact_key=payload.fact_key,
            fact_value=payload.fact_value,
            confidence=payload.confidence,
            source_turn=turn_num,
        )


@app.delete("/api/memory/{session_id}/{fact_id}")
def api_delete_memory(session_id: str, fact_id: int) -> dict[str, object]:
    with get_db() as conn:
        deleted = delete_memory_fact(conn, session_id, fact_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Memory fact {fact_id} not found in session '{session_id}'.")
        return {"deleted": True, "fact_id": fact_id, "session_id": session_id}


@app.get("/api/rag/documents", response_model=RagCorpusResponse)
def api_rag_documents(
    q: Optional[str] = Query(default=None, max_length=300),
    top_k: int = Query(default=6, ge=1, le=12),
) -> RagCorpusResponse:
    with get_db() as conn:
        chunks = list_all_rag_chunks(conn)
        grouped: dict[str, list] = defaultdict(list)
        titles: dict[str, str] = {}
        for ch in chunks:
            grouped[ch.doc_id].append(ch)
            titles[ch.doc_id] = ch.doc_title

        docs = [
            RagDocumentGroup(
                doc_id=doc_id,
                doc_title=titles[doc_id],
                chunk_count=len(doc_chunks),
                chunks=doc_chunks,
            )
            for doc_id, doc_chunks in sorted(grouped.items())
        ]

        hits = []
        clean_q = (q or "").strip()
        if clean_q:
            res = run_rag_search(conn, RagSearchInput(query=clean_q, top_k=top_k))
            hits = res.citations

        return RagCorpusResponse(
            total_documents=len(docs),
            total_chunks=len(chunks),
            query=clean_q or None,
            documents=docs,
            search_hits=hits,
        )


@app.get("/api/schemas", response_model=list[SchemaContractInfo])
def api_get_schemas() -> list[SchemaContractInfo]:
    items: list[SchemaContractInfo] = []
    for name, model_cls in CONTRACT_MODELS.items():
        schema = model_cls.model_json_schema()
        items.append(
            SchemaContractInfo(
                name=name,  # type: ignore[arg-type]
                description=_CONTRACT_DESCRIPTIONS[name],  # type: ignore[index]
                required_fields=list(schema.get("required", [])),
                json_schema=schema,
            )
        )
    return items


# Serve prebuilt Vite frontend in self-contained Docker / single-port deployments
_DIST_DIR = _PROJECT_ROOT / "dist"
_INDEX_HTML = _DIST_DIR / "index.html"
if _INDEX_HTML.is_file():
    _ASSETS_DIR = _DIST_DIR / "assets"
    if _ASSETS_DIR.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS_DIR)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found.")
        candidate = (_DIST_DIR / full_path).resolve()
        if full_path and candidate.is_file() and _DIST_DIR.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        return FileResponse(str(_INDEX_HTML))

