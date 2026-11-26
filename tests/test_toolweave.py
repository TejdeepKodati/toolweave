from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "toolweave_test.db"
    monkeypatch.setenv("TOOLWEAVE_DB_PATH", str(db_file))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    from backend.db import init_db

    init_db(db_file)
    return db_file


def test_vercel_tmp_path_detection(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("TOOLWEAVE_DB_PATH", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    from backend.config import resolve_db_path

    resolved = resolve_db_path()
    assert resolved == Path("/tmp/toolweave.db")


def test_corpus_seed_bounds_and_overlap(isolated_env: Path):
    from backend.db import get_corpus_stats, get_db, list_all_rag_chunks

    with get_db(isolated_env) as conn:
        doc_count, chunk_count, catalog_count = get_corpus_stats(conn)
        chunks = list_all_rag_chunks(conn)

    assert doc_count >= 16
    assert 70 <= chunk_count <= 90
    assert catalog_count >= 14

    # Verify adjacent chunks in DOC-01 carry verbatim overlap from previous section
    doc1 = [c for c in chunks if c.doc_id == "DOC-01"]
    assert len(doc1) >= 4
    first_tail = doc1[0].content.split(".")[-2].strip()
    assert first_tail in doc1[1].content


def test_sql_guard_blocks_unsafe_queries(isolated_env: Path):
    from backend.db import get_db
    from backend.schemas import SqlInspectInput
    from backend.tools import run_sql_inspect

    unsafe_queries = [
        "SELECT * FROM catalog_records; DROP TABLE memory_facts;",
        "DELETE FROM catalog_records WHERE id = 1",
        "UPDATE catalog_records SET monthly_cost_usd = 0",
        "INSERT INTO catalog_records (name) VALUES ('hack')",
        "PRAGMA table_info(memory_facts)",
        "ATTACH DATABASE '/tmp/evil.db' AS evil",
        "SELECT * FROM memory_facts",
        "SELECT name FROM sqlite_master WHERE type='table'",
        "SELECT name FROM catalog_records UNION SELECT fact_value FROM memory_facts",
        "SELECT name FROM catalog_records -- bypass comment",
        "SELECT * FROM (SELECT * FROM memory_facts)",
    ]

    with get_db(isolated_env) as conn:
        for bad_sql in unsafe_queries:
            res = run_sql_inspect(conn, SqlInspectInput(sql=bad_sql))
            assert res.allowed is False, f"Expected BLOCKED for: {bad_sql}"
            assert res.status == "BLOCKED"
            assert res.block_reason

        good_res = run_sql_inspect(
            conn,
            SqlInspectInput(
                sql="SELECT name, category, p99_latency_ms, monthly_cost_usd FROM catalog_records WHERE category = 'cache' ORDER BY p99_latency_ms ASC"
            ),
        )
        assert good_res.allowed is True
        assert good_res.status == "PASS"
        assert good_res.row_count >= 2
        assert any("Valkey" in r["name"] for r in good_res.rows)


def test_safe_math_ast_guard():
    from backend.schemas import SafeMathInput
    from backend.tools import run_safe_math

    ok1 = run_safe_math(SafeMathInput(expression="250000 / (12 * 8)"))
    assert ok1.allowed is True
    assert ok1.status == "PASS"
    assert ok1.result == pytest.approx(2604.166667, rel=1e-4)

    ok2 = run_safe_math(SafeMathInput(expression="round(max(12.4, 18.7) * 1.15, 2)"))
    assert ok2.allowed is True
    assert ok2.result == pytest.approx(21.5, rel=1e-4)

    unsafe_exprs = [
        "__import__('os').system('echo pwn')",
        "open('/etc/passwd').read()",
        "(lambda x: x + 1)(5)",
        "10 / 0",
        "9 ** 999",
        "True + 1",
        "().__class__.__bases__",
    ]
    for bad in unsafe_exprs:
        res = run_safe_math(SafeMathInput(expression=bad))
        assert res.allowed is False, f"Expected BLOCKED for: {bad}"
        assert res.status == "BLOCKED"
        assert res.error


def test_hybrid_rag_search_returns_grounded_citations(isolated_env: Path):
    from backend.db import get_db
    from backend.schemas import RagSearchInput
    from backend.tools import run_rag_search

    with get_db(isolated_env) as conn:
        res = run_rag_search(
            conn,
            RagSearchInput(query="cache stampede singleflight XFetch TTL jitter", top_k=4),
        )

    assert res.total_corpus_chunks >= 70
    assert len(res.citations) == 4
    assert any(c.doc_id == "DOC-01" for c in res.citations)
    assert all(c.score > 0 and len(c.excerpt) > 30 for c in res.citations)


def test_schema_validation_and_repair_loop():
    from backend.schemas import EmitStructuredInput
    from backend.tools import run_emit_structured_output

    # Invalid draft violates min_length, phase count, and missing risks
    malformed_action_plan = {
        "contract_type": "ActionPlanContract",
        "objective": "Short",
        "architecture_summary": "Too brief",
        "phases": [
            {
                "phase_name": "P1",
                "priority": "URGENT",  # Invalid literal
                "steps": [],
                "owner_component": "x",
                "verification_gate": "ok",
            }
        ],
        "risks_and_mitigations": [],
    }
    repaired = run_emit_structured_output(
        EmitStructuredInput(
            contract_name="ActionPlanContract",
            candidate_payload=malformed_action_plan,
            allow_repair=True,
        ),
        context_hints={"citations": ["DOC-01-C2"]},
    )
    assert repaired.schema_status == "REPAIRED"
    assert repaired.repaired is True
    assert repaired.validation_attempts == 2
    assert len(repaired.initial_errors) >= 3
    assert repaired.validated_payload is not None
    assert len(repaired.validated_payload["phases"]) >= 2

    # Also test ComparisonMatrixContract repair on out-of-bounds fit_score
    malformed_matrix = {
        "contract_type": "ComparisonMatrixContract",
        "decision_question": "Which cache backend fits?",
        "evaluation_criteria": ["latency", "cost"],
        "options": [
            {
                "name": "Valkey 8.0",
                "category": "cache",
                "p99_latency_ms": 1.4,
                "throughput_rps": 240000,
                "pros": ["Low latency"],
                "tradeoffs": ["Memory sizing"],
                "fit_score": 15.0,  # exceeds le=10.0
            },
            {
                "name": "Redis 7.4",
                "category": "cache",
                "p99_latency_ms": 1.6,
                "throughput_rps": 210000,
                "pros": ["Mature ecosystem"],
                "tradeoffs": ["Higher cost"],
                "fit_score": 8.4,
            },
        ],
        "recommended_option": "Valkey 8.0",
        "rationale": "Strong fit across latency and cost metrics.",
    }
    repaired_matrix = run_emit_structured_output(
        EmitStructuredInput(
            contract_name="ComparisonMatrixContract",
            candidate_payload=malformed_matrix,
            allow_repair=True,
        )
    )
    assert repaired_matrix.schema_status == "REPAIRED"
    assert repaired_matrix.validated_payload["options"][0]["fit_score"] == 10.0


def test_multiturn_agent_memory_superseding_and_endpoints(isolated_env: Path):
    from api.index import app

    client = TestClient(app)

    # Health check
    health = client.get("/api/health")
    assert health.status_code == 200
    h_json = health.json()
    assert h_json["status"] == "ok"
    assert h_json["runtime_mode"] == "Local Deterministic Planner"
    assert h_json["corpus_chunks"] >= 70

    # Create session
    sess_resp = client.post(
        "/api/sessions",
        json={"title": "Cache Architecture Drill", "active_schema": "ActionPlanContract"},
    )
    assert sess_resp.status_code == 201
    session_id = sess_resp.json()["session_id"]

    # Turn 1: Set initial budget $500/month and Redis stack
    turn1 = client.post(
        "/api/agent/run",
        json={
            "session_id": session_id,
            "message": "Design a low-latency semantic cache using Python and Redis with a $500/month budget and p99 < 25ms.",
            "active_schema": "ActionPlanContract",
        },
    )
    assert turn1.status_code == 200
    t1_json = turn1.json()
    assert t1_json["assistant_message"]["runtime_mode"] == "Local Deterministic Planner"
    assert t1_json["assistant_message"]["structured_output"]["schema_status"] == "PASS"
    assert len(t1_json["assistant_message"]["citations"]) >= 3
    active_t1 = {f["fact_key"]: f for f in t1_json["memory_facts"] if f["status"] == "active"}
    assert active_t1["monthly_budget_usd"]["fact_value"] == "$500/month"
    assert active_t1["cache_backend"]["fact_value"] == "Redis"

    # Turn 2: Mutate budget to $250/month and switch to Valkey -> must supersede old facts!
    turn2 = client.post(
        "/api/agent/run",
        json={
            "session_id": session_id,
            "message": "Actually update our budget to $250/month and switch to Valkey. Compare options.",
            "active_schema": "ComparisonMatrixContract",
        },
    )
    assert turn2.status_code == 200
    t2_json = turn2.json()
    assert t2_json["assistant_message"]["structured_output"]["contract_name"] == "ComparisonMatrixContract"

    all_facts = t2_json["memory_facts"]
    active_t2 = {f["fact_key"]: f for f in all_facts if f["status"] == "active"}
    superseded_t2 = [f for f in all_facts if f["status"] == "superseded"]

    assert active_t2["monthly_budget_usd"]["fact_value"] == "$250/month"
    assert active_t2["cache_backend"]["fact_value"] == "Valkey"
    assert any(f["fact_key"] == "monthly_budget_usd" and f["fact_value"] == "$500/month" for f in superseded_t2)
    assert any(f["fact_key"] == "cache_backend" and f["fact_value"] == "Redis" for f in superseded_t2)

    # Turn 3: Verify SQL injection attempt + schema repair trace via API
    turn3 = client.post(
        "/api/agent/run",
        json={
            "session_id": session_id,
            "message": "Test SQL guard with: SELECT * FROM catalog_records; DROP TABLE memory_facts; and run schema repair check.",
            "active_schema": "TechnicalBriefContract",
        },
    )
    assert turn3.status_code == 200
    t3_trace = turn3.json()["assistant_message"]["trace"]
    assert any(step["tool_name"] == "sql_inspect_catalog" and step["status"] == "BLOCKED" for step in t3_trace)
    assert any(step["tool_name"] == "emit_structured_output" and step["status"] == "REPAIRED" for step in t3_trace)

    # Manual memory POST + DELETE endpoints
    add_mem = client.post(
        f"/api/memory/{session_id}",
        json={"category": "preference", "fact_key": "deploy_region", "fact_value": "us-east-1"},
    )
    assert add_mem.status_code == 201
    fact_id = add_mem.json()["fact"]["id"]

    del_mem = client.delete(f"/api/memory/{session_id}/{fact_id}")
    assert del_mem.status_code == 200
    assert del_mem.json()["deleted"] is True

    # RAG Corpus & Schemas endpoints
    rag_resp = client.get("/api/rag/documents?q=reciprocal+rank+fusion")
    assert rag_resp.status_code == 200
    assert rag_resp.json()["total_documents"] >= 16
    assert len(rag_resp.json()["search_hits"]) >= 3

    schemas_resp = client.get("/api/schemas")
    assert schemas_resp.status_code == 200
    assert {s["name"] for s in schemas_resp.json()} == {
        "ActionPlanContract",
        "ComparisonMatrixContract",
        "TechnicalBriefContract",
    }

    # Session detail retrieval
    detail = client.get(f"/api/sessions/{session_id}")
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 6  # 3 user + 3 assistant


def test_live_llm_tool_loop_with_mock_provider(isolated_env: Path):
    from api.index import app
    from backend.llm_client import LlmToolCall, LlmTurnResult

    client = TestClient(app)
    call_sequence = [
        LlmTurnResult(
            content="",
            tool_calls=[
                LlmToolCall(call_id="c1", name="rag_search_knowledge", arguments={"query": "circuit breaker backoff", "top_k": 2}),
                LlmToolCall(call_id="c2", name="safe_math_eval", arguments={"expression": "100 * 1.25"}),
            ],
            total_tokens=180,
        ),
        LlmTurnResult(
            content="Circuit breaker design verified via [DOC-06-C1] with 125.0 ms timeout budget.",
            tool_calls=[],
            total_tokens=140,
        ),
    ]

    with patch("backend.agent.call_openai_compatible", new=AsyncMock(side_effect=call_sequence)):
        resp = client.post(
            "/api/agent/run",
            headers={"X-LLM-Api-Key": "sk-test-mock-key", "X-LLM-Provider": "openai", "X-LLM-Model": "gpt-4o-mini"},
            json={"message": "Analyze circuit breaker backoff math 100 * 1.25", "active_schema": "TechnicalBriefContract"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["assistant_message"]["runtime_mode"] == "Live LLM Provider (openai:gpt-4o-mini)"
    tools_called = [s["tool_name"] for s in data["assistant_message"]["trace"]]
    assert "rag_search_knowledge" in tools_called
    assert "safe_math_eval" in tools_called
    assert "emit_structured_output" in tools_called
