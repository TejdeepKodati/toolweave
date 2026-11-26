from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from backend.config import get_settings
from backend.corpus_data import CATALOG_SEED_RECORDS, build_overlapping_chunks
from backend.embeddings import embed_text, vector_to_blob
from backend.schemas import (
    ContractName,
    MemoryCategory,
    MemoryFactRecord,
    MemoryUpsertOutput,
    MessageRecord,
    RagChunkSummary,
    RagCitation,
    SessionSummary,
    StructuredOutcomeRecord,
    ToolTraceStep,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.DatabaseError:
        pass
    return conn


@contextmanager
def get_db(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    resolved = db_path or get_settings().db_path
    conn = _connect(resolved)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[Path] = None) -> Path:
    """Create schema tables and idempotently seed catalog and hybrid RAG corpus."""
    resolved = db_path or get_settings().db_path
    with get_db(resolved) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                active_schema TEXT NOT NULL DEFAULT 'ActionPlanContract',
                total_tokens INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                trace_json TEXT NOT NULL DEFAULT '[]',
                structured_json TEXT,
                citations_json TEXT NOT NULL DEFAULT '[]',
                runtime_mode TEXT NOT NULL DEFAULT 'Local Deterministic Planner',
                latency_ms REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_messages_session_id
                ON messages (session_id, id);

            CREATE TABLE IF NOT EXISTS memory_facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                category TEXT NOT NULL,
                fact_key TEXT NOT NULL,
                fact_value TEXT NOT NULL,
                confidence REAL NOT NULL DEFAULT 0.9,
                status TEXT NOT NULL DEFAULT 'active',
                source_turn INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_memory_session_key_status
                ON memory_facts (session_id, fact_key, status);

            CREATE TABLE IF NOT EXISTS catalog_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                category TEXT NOT NULL,
                language TEXT NOT NULL,
                license TEXT NOT NULL,
                p99_latency_ms REAL NOT NULL,
                throughput_rps INTEGER NOT NULL,
                memory_mb INTEGER NOT NULL,
                monthly_cost_usd INTEGER NOT NULL,
                ha_supported INTEGER NOT NULL,
                summary TEXT NOT NULL,
                recommended_use_case TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS rag_chunks (
                chunk_id TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL,
                doc_title TEXT NOT NULL,
                section TEXT NOT NULL,
                chunk_index INTEGER NOT NULL,
                token_estimate INTEGER NOT NULL,
                content TEXT NOT NULL,
                embedding BLOB NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS rag_fts USING fts5(
                chunk_id UNINDEXED,
                doc_title,
                section,
                content,
                tokenize='porter unicode61'
            );
            """
        )

        # Idempotent catalog seed
        existing_catalog = conn.execute("SELECT COUNT(*) FROM catalog_records").fetchone()[0]
        if existing_catalog == 0:
            conn.executemany(
                """
                INSERT INTO catalog_records (
                    name, category, language, license, p99_latency_ms,
                    throughput_rps, memory_mb, monthly_cost_usd, ha_supported,
                    summary, recommended_use_case
                ) VALUES (
                    :name, :category, :language, :license, :p99_latency_ms,
                    :throughput_rps, :memory_mb, :monthly_cost_usd, :ha_supported,
                    :summary, :recommended_use_case
                )
                """,
                CATALOG_SEED_RECORDS,
            )

        # Idempotent RAG chunk + FTS5 seed
        chunks = build_overlapping_chunks()
        existing_chunks = conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0]
        if existing_chunks != len(chunks):
            conn.execute("DELETE FROM rag_chunks")
            conn.execute("DELETE FROM rag_fts")
            chunk_rows = []
            fts_rows = []
            for c in chunks:
                emb = embed_text(f"{c.doc_title}. {c.section}. {c.content}")
                chunk_rows.append(
                    (
                        c.chunk_id,
                        c.doc_id,
                        c.doc_title,
                        c.section,
                        c.chunk_index,
                        c.token_estimate,
                        c.content,
                        vector_to_blob(emb),
                    )
                )
                fts_rows.append((c.chunk_id, c.doc_title, c.section, c.content))

            conn.executemany(
                """
                INSERT INTO rag_chunks (
                    chunk_id, doc_id, doc_title, section,
                    chunk_index, token_estimate, content, embedding
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                chunk_rows,
            )
            conn.executemany(
                """
                INSERT INTO rag_fts (chunk_id, doc_title, section, content)
                VALUES (?, ?, ?, ?)
                """,
                fts_rows,
            )

        # Ensure an initial workspace session exists on clean startup
        existing_sessions = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        if existing_sessions == 0:
            conn.execute(
                """
                INSERT INTO sessions (session_id, title, created_at, active_schema, total_tokens)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("sess-workbench-01", "Untitled Architecture Session", utc_now_iso(), "ActionPlanContract", 0),
            )
    return resolved


def _row_to_session(row: sqlite3.Row) -> SessionSummary:
    return SessionSummary(
        session_id=row["session_id"],
        title=row["title"],
        active_schema=row["active_schema"],
        total_tokens=row["total_tokens"],
        created_at=row["created_at"],
        message_count=row["message_count"],
        active_memory_count=row["active_memory_count"],
    )


def _row_to_fact(row: sqlite3.Row) -> MemoryFactRecord:
    return MemoryFactRecord(
        id=row["id"],
        session_id=row["session_id"],
        category=row["category"],
        fact_key=row["fact_key"],
        fact_value=row["fact_value"],
        confidence=float(row["confidence"]),
        status=row["status"],
        source_turn=int(row["source_turn"]),
        updated_at=row["updated_at"],
    )


def _row_to_message(row: sqlite3.Row) -> MessageRecord:
    raw_trace = json.loads(row["trace_json"] or "[]")
    trace = [ToolTraceStep.model_validate(step) for step in raw_trace]
    raw_citations = json.loads(row["citations_json"] or "[]")
    citations = [RagCitation.model_validate(c) for c in raw_citations]
    structured_raw = json.loads(row["structured_json"]) if row["structured_json"] else None
    structured = StructuredOutcomeRecord.model_validate(structured_raw) if structured_raw else None
    return MessageRecord(
        id=row["id"],
        session_id=row["session_id"],
        role=row["role"],
        content=row["content"],
        trace=trace,
        structured_output=structured,
        citations=citations,
        runtime_mode=row["runtime_mode"],
        latency_ms=float(row["latency_ms"]),
        created_at=row["created_at"],
    )


def list_sessions(conn: sqlite3.Connection) -> list[SessionSummary]:
    rows = conn.execute(
        """
        SELECT
            s.session_id,
            s.title,
            s.created_at,
            s.active_schema,
            s.total_tokens,
            (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.session_id) AS message_count,
            (SELECT COUNT(*) FROM memory_facts f WHERE f.session_id = s.session_id AND f.status = 'active') AS active_memory_count
        FROM sessions s
        ORDER BY s.rowid DESC
        """
    ).fetchall()
    return [_row_to_session(r) for r in rows]


def get_session(conn: sqlite3.Connection, session_id: str) -> Optional[SessionSummary]:
    row = conn.execute(
        """
        SELECT
            s.session_id,
            s.title,
            s.created_at,
            s.active_schema,
            s.total_tokens,
            (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.session_id) AS message_count,
            (SELECT COUNT(*) FROM memory_facts f WHERE f.session_id = s.session_id AND f.status = 'active') AS active_memory_count
        FROM sessions s
        WHERE s.session_id = ?
        """,
        (session_id,),
    ).fetchone()
    return _row_to_session(row) if row else None


def create_session(
    conn: sqlite3.Connection,
    title: Optional[str] = None,
    active_schema: ContractName = "ActionPlanContract",
    session_id: Optional[str] = None,
) -> SessionSummary:
    sid = session_id or f"sess-{uuid.uuid4().hex[:8]}"
    clean_title = (title or "").strip() or "New Architecture Session"
    conn.execute(
        """
        INSERT INTO sessions (session_id, title, created_at, active_schema, total_tokens)
        VALUES (?, ?, ?, ?, 0)
        """,
        (sid, clean_title, utc_now_iso(), active_schema),
    )
    session = get_session(conn, sid)
    assert session is not None
    return session


def update_session_metadata(
    conn: sqlite3.Connection,
    session_id: str,
    *,
    title: Optional[str] = None,
    active_schema: Optional[ContractName] = None,
    add_tokens: int = 0,
) -> None:
    if title is not None:
        conn.execute("UPDATE sessions SET title = ? WHERE session_id = ?", (title[:120], session_id))
    if active_schema is not None:
        conn.execute("UPDATE sessions SET active_schema = ? WHERE session_id = ?", (active_schema, session_id))
    if add_tokens > 0:
        conn.execute(
            "UPDATE sessions SET total_tokens = total_tokens + ? WHERE session_id = ?",
            (add_tokens, session_id),
        )


def list_messages(conn: sqlite3.Connection, session_id: str) -> list[MessageRecord]:
    rows = conn.execute(
        "SELECT * FROM messages WHERE session_id = ? ORDER BY id ASC",
        (session_id,),
    ).fetchall()
    return [_row_to_message(r) for r in rows]


def insert_message(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    role: str,
    content: str,
    trace: Optional[list[ToolTraceStep]] = None,
    structured_output: Optional[StructuredOutcomeRecord] = None,
    citations: Optional[list[RagCitation]] = None,
    runtime_mode: str = "Local Deterministic Planner",
    latency_ms: float = 0.0,
) -> MessageRecord:
    trace_json = json.dumps([t.model_dump() for t in (trace or [])])
    citations_json = json.dumps([c.model_dump() for c in (citations or [])])
    structured_json = json.dumps(structured_output.model_dump()) if structured_output else None
    cur = conn.execute(
        """
        INSERT INTO messages (
            session_id, role, content, trace_json, structured_json,
            citations_json, runtime_mode, latency_ms, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session_id,
            role,
            content,
            trace_json,
            structured_json,
            citations_json,
            runtime_mode,
            round(latency_ms, 2),
            utc_now_iso(),
        ),
    )
    row = conn.execute("SELECT * FROM messages WHERE id = ?", (cur.lastrowid,)).fetchone()
    assert row is not None
    return _row_to_message(row)


def count_user_turns(conn: sqlite3.Connection, session_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM messages WHERE session_id = ? AND role = 'user'",
        (session_id,),
    ).fetchone()
    return int(row[0]) if row else 0


def list_memory_facts(
    conn: sqlite3.Connection,
    session_id: str,
    *,
    category: Optional[MemoryCategory] = None,
    query: Optional[str] = None,
    include_superseded: bool = True,
) -> list[MemoryFactRecord]:
    clauses = ["session_id = ?"]
    params: list[Any] = [session_id]

    if not include_superseded:
        clauses.append("status = 'active'")
    if category is not None:
        clauses.append("category = ?")
        params.append(category)
    if query:
        q = f"%{query.strip().lower()}%"
        clauses.append("(LOWER(fact_key) LIKE ? OR LOWER(fact_value) LIKE ?)")
        params.extend([q, q])

    sql = (
        f"SELECT * FROM memory_facts WHERE {' AND '.join(clauses)} "
        "ORDER BY CASE WHEN status = 'active' THEN 0 ELSE 1 END, id DESC"
    )
    rows = conn.execute(sql, params).fetchall()
    return [_row_to_fact(r) for r in rows]


def upsert_memory_fact(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    category: MemoryCategory,
    fact_key: str,
    fact_value: str,
    confidence: float = 0.92,
    source_turn: int = 1,
) -> MemoryUpsertOutput:
    normalized_key = "_".join(fact_key.strip().lower().split())
    clean_value = fact_value.strip()
    now_iso = utc_now_iso()

    active_rows = conn.execute(
        """
        SELECT * FROM memory_facts
        WHERE session_id = ? AND fact_key = ? AND status = 'active'
        ORDER BY id DESC
        """,
        (session_id, normalized_key),
    ).fetchall()

    if active_rows and active_rows[0]["fact_value"].strip().lower() == clean_value.lower() and len(active_rows) == 1:
        # Refresh timestamp & confidence on identical active value without creating redundant history
        row_id = active_rows[0]["id"]
        conn.execute(
            "UPDATE memory_facts SET confidence = ?, updated_at = ? WHERE id = ?",
            (confidence, now_iso, row_id),
        )
        refreshed = conn.execute("SELECT * FROM memory_facts WHERE id = ?", (row_id,)).fetchone()
        assert refreshed is not None
        return MemoryUpsertOutput(
            action="unchanged",
            fact=_row_to_fact(refreshed),
            superseded_ids=[],
            previous_value=None,
        )

    superseded_ids: list[int] = []
    previous_value: Optional[str] = None
    if active_rows:
        superseded_ids = [int(r["id"]) for r in active_rows]
        previous_value = str(active_rows[0]["fact_value"])
        placeholders = ",".join("?" for _ in superseded_ids)
        conn.execute(
            f"UPDATE memory_facts SET status = 'superseded', updated_at = ? WHERE id IN ({placeholders})",
            [now_iso, *superseded_ids],
        )

    cur = conn.execute(
        """
        INSERT INTO memory_facts (
            session_id, category, fact_key, fact_value,
            confidence, status, source_turn, updated_at
        ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?)
        """,
        (session_id, category, normalized_key, clean_value, confidence, source_turn, now_iso),
    )
    inserted = conn.execute("SELECT * FROM memory_facts WHERE id = ?", (cur.lastrowid,)).fetchone()
    assert inserted is not None
    action = "superseded_and_inserted" if superseded_ids else "inserted"
    return MemoryUpsertOutput(
        action=action,
        fact=_row_to_fact(inserted),
        superseded_ids=superseded_ids,
        previous_value=previous_value,
    )


def delete_memory_fact(conn: sqlite3.Connection, session_id: str, fact_id: int) -> bool:
    cur = conn.execute(
        "DELETE FROM memory_facts WHERE session_id = ? AND id = ?",
        (session_id, fact_id),
    )
    return cur.rowcount > 0


def list_all_rag_chunks(conn: sqlite3.Connection) -> list[RagChunkSummary]:
    rows = conn.execute(
        """
        SELECT chunk_id, doc_id, doc_title, section, chunk_index, token_estimate, content
        FROM rag_chunks
        ORDER BY doc_id ASC, chunk_index ASC
        """
    ).fetchall()
    return [
        RagChunkSummary(
            chunk_id=r["chunk_id"],
            doc_id=r["doc_id"],
            doc_title=r["doc_title"],
            section=r["section"],
            chunk_index=int(r["chunk_index"]),
            token_estimate=int(r["token_estimate"]),
            content=r["content"],
        )
        for r in rows
    ]


def get_corpus_stats(conn: sqlite3.Connection) -> tuple[int, int, int]:
    doc_count = conn.execute("SELECT COUNT(DISTINCT doc_id) FROM rag_chunks").fetchone()[0]
    chunk_count = conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0]
    catalog_count = conn.execute("SELECT COUNT(*) FROM catalog_records").fetchone()[0]
    return int(doc_count), int(chunk_count), int(catalog_count)
