-- Production PostgreSQL Schema for ToolWeave
-- Supports persistent multi-turn SQL memory, structured execution traces,
-- allowlisted catalog benchmarks, and hybrid lexical + vector RAG chunks.

CREATE EXTENSION IF NOT EXISTS pgcrypto;
-- Optional for native vector similarity in PostgreSQL:
-- CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    active_schema TEXT NOT NULL DEFAULT 'ActionPlanContract',
    total_tokens INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS messages (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    trace_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    structured_json JSONB,
    citations_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    runtime_mode TEXT NOT NULL DEFAULT 'Local Deterministic Planner',
    latency_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_messages_session_created
    ON messages (session_id, created_at ASC);

CREATE TABLE IF NOT EXISTS memory_facts (
    id BIGSERIAL PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    category TEXT NOT NULL CHECK (category IN ('preference', 'constraint', 'goal', 'stack', 'budget')),
    fact_key TEXT NOT NULL,
    fact_value TEXT NOT NULL,
    confidence DOUBLE PRECISION NOT NULL DEFAULT 0.9 CHECK (confidence >= 0.0 AND confidence <= 1.0),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'superseded')),
    source_turn INTEGER NOT NULL DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_memory_facts_session_key_status
    ON memory_facts (session_id, fact_key, status);

CREATE TABLE IF NOT EXISTS catalog_records (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    language TEXT NOT NULL,
    license TEXT NOT NULL,
    p99_latency_ms DOUBLE PRECISION NOT NULL,
    throughput_rps INTEGER NOT NULL,
    memory_mb INTEGER NOT NULL,
    monthly_cost_usd INTEGER NOT NULL,
    ha_supported BOOLEAN NOT NULL DEFAULT TRUE,
    summary TEXT NOT NULL,
    recommended_use_case TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_catalog_category_latency
    ON catalog_records (category, p99_latency_ms);

CREATE TABLE IF NOT EXISTS rag_chunks (
    chunk_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL,
    doc_title TEXT NOT NULL,
    section TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    token_estimate INTEGER NOT NULL,
    content TEXT NOT NULL,
    search_tsv TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('english', coalesce(doc_title, '') || ' ' || coalesce(section, '') || ' ' || coalesce(content, ''))
    ) STORED,
    embedding_f32 BYTEA NOT NULL
    -- When pgvector is enabled, optionally store: embedding VECTOR(256)
);

CREATE INDEX IF NOT EXISTS idx_rag_chunks_tsv
    ON rag_chunks USING GIN (search_tsv);

CREATE INDEX IF NOT EXISTS idx_rag_chunks_doc_idx
    ON rag_chunks (doc_id, chunk_index);
