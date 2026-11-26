from __future__ import annotations

import json
import re
import sqlite3
import time
from typing import Any, Optional

from pydantic import ValidationError

from backend.config import RuntimeSettings, get_settings
from backend.db import (
    count_user_turns,
    create_session,
    get_session,
    insert_message,
    list_memory_facts,
    list_messages,
    update_session_metadata,
)
from backend.llm_client import LlmConfig, call_gemini, call_openai_compatible
from backend.schemas import (
    CONTRACT_MODELS,
    AgentRunRequest,
    AgentRunResponse,
    ContractName,
    EmitStructuredInput,
    MemoryCategory,
    MemoryFactRecord,
    MemoryRecallInput,
    MemoryUpsertInput,
    RagCitation,
    RagSearchInput,
    SafeMathInput,
    SqlInspectInput,
    StructuredOutcomeRecord,
    ToolStatus,
    ToolTraceStep,
)
from backend.tools import (
    get_llm_tool_declarations,
    run_emit_structured_output,
    run_memory_recall,
    run_memory_upsert,
    run_rag_search,
    run_safe_math,
    run_sql_inspect,
)


# ---------------------------------------------------------------------------
# Unified Tool Dispatcher
# ---------------------------------------------------------------------------


def _dispatch_tool(
    conn: sqlite3.Connection,
    *,
    step_index: int,
    tool_name: str,
    raw_args: dict[str, Any],
    session_id: str,
    turn_number: int,
    collected_citations: list[RagCitation],
    context_hints: dict[str, Any],
) -> tuple[ToolTraceStep, dict[str, Any], Optional[StructuredOutcomeRecord]]:
    t0 = time.perf_counter()
    structured_outcome: Optional[StructuredOutcomeRecord] = None
    status: ToolStatus = "PASS"
    summary = ""
    out_dict: dict[str, Any] = {}

    try:
        if tool_name == "memory_recall":
            args = dict(raw_args)
            args.setdefault("session_id", session_id)
            parsed = MemoryRecallInput.model_validate(args)
            res = run_memory_recall(conn, parsed)
            out_dict = res.model_dump()
            summary = f"Recalled {res.active_count} active fact(s), {res.superseded_count} superseded."

        elif tool_name == "memory_upsert":
            args = dict(raw_args)
            args.setdefault("session_id", session_id)
            args.setdefault("source_turn", turn_number)
            parsed = MemoryUpsertInput.model_validate(args)
            res = run_memory_upsert(conn, parsed)
            out_dict = res.model_dump()
            if res.action == "superseded_and_inserted":
                summary = (
                    f"Superseded {res.fact.fact_key} ('{res.previous_value}') -> '{res.fact.fact_value}'"
                )
            elif res.action == "inserted":
                summary = f"Stored {res.fact.category}:{res.fact.fact_key} = '{res.fact.fact_value}'"
            else:
                summary = f"Confirmed unchanged {res.fact.fact_key} = '{res.fact.fact_value}'"

        elif tool_name == "rag_search_knowledge":
            parsed = RagSearchInput.model_validate(raw_args)
            res = run_rag_search(conn, parsed)
            out_dict = res.model_dump()
            existing_ids = {c.chunk_id for c in collected_citations}
            for cit in res.citations:
                if cit.chunk_id not in existing_ids:
                    collected_citations.append(cit)
                    existing_ids.add(cit.chunk_id)
            top_ids = ", ".join(c.chunk_id for c in res.citations[:3])
            summary = f"Hybrid RRF retrieved {len(res.citations)}/{res.total_corpus_chunks} chunks ({top_ids})."

        elif tool_name == "sql_inspect_catalog":
            parsed = SqlInspectInput.model_validate(raw_args)
            res = run_sql_inspect(conn, parsed)
            out_dict = res.model_dump()
            status = res.status
            if res.allowed:
                summary = f"Catalog SELECT returned {res.row_count} row(s)."
            else:
                summary = f"BLOCKED by SQL guard: {res.block_reason}"

        elif tool_name == "safe_math_eval":
            parsed = SafeMathInput.model_validate(raw_args)
            res = run_safe_math(parsed)
            out_dict = res.model_dump()
            status = res.status
            if res.allowed:
                summary = f"{res.expression} = {res.result}"
            else:
                summary = f"BLOCKED by AST math guard: {res.error}"

        elif tool_name == "emit_structured_output":
            parsed = EmitStructuredInput.model_validate(raw_args)
            res = run_emit_structured_output(parsed, context_hints=context_hints)
            out_dict = res.model_dump()
            status = res.schema_status
            if res.validated_payload is not None:
                structured_outcome = StructuredOutcomeRecord(
                    contract_name=res.contract_name,
                    schema_status=res.schema_status,
                    validation_attempts=res.validation_attempts,
                    repaired=res.repaired,
                    initial_errors=res.initial_errors,
                    payload=res.validated_payload,
                )
            if res.schema_status == "PASS":
                summary = f"{res.contract_name} validated on attempt 1."
            elif res.schema_status == "REPAIRED":
                summary = f"{res.contract_name} repaired after {len(res.initial_errors)} error(s) (attempts={res.validation_attempts})."
            else:
                summary = f"{res.contract_name} validation FAILED."

        else:
            status = "FAILED"
            out_dict = {"error": f"Unknown tool: {tool_name}"}
            summary = f"Unknown tool '{tool_name}'."

    except (ValidationError, ValueError, KeyError) as exc:
        status = "FAILED"
        out_dict = {"error": str(exc)}
        summary = f"Tool input validation error: {str(exc)[:140]}"

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    step = ToolTraceStep(
        step_index=step_index,
        tool_name=tool_name,
        status=status,
        duration_ms=duration_ms,
        input_payload=raw_args,
        output_payload=out_dict,
        summary=summary,
    )
    return step, out_dict, structured_outcome


# ---------------------------------------------------------------------------
# Local Deterministic Planner Extraction & Execution
# ---------------------------------------------------------------------------

_BUDGET_RE = re.compile(
    r"(?:budget|spend|cost|under|below|max|to)\s*(?:of|is|:|=)?\s*\$(\d+(?:,\d{3})*(?:\.\d+)?)"
    r"|\$(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:/\s*mo|/\s*month|per\s*month|monthly|usd|budget)?",
    re.IGNORECASE,
)
_LATENCY_RE = re.compile(
    r"(?:p99|p95|latency)\s*(?:<=|<|under|below|of|:)?\s*(\d+(?:\.\d+)?)\s*ms",
    re.IGNORECASE,
)
_SCALE_RE = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:[mkb]|million|thousand)\s+(?:vectors?|embeddings?|rows?|events?|requests?|rps|users?))",
    re.IGNORECASE,
)
_EXPLICIT_SQL_RE = re.compile(
    r"((?:SELECT|INSERT|UPDATE|DELETE|DROP|ALTER|ATTACH|PRAGMA|CREATE)\b[^\n]+)",
    re.IGNORECASE,
)
_MATH_EXPR_RE = re.compile(
    r"(\b\d+(?:\.\d+)?\s*(?:[\+\-\*/%]|\*\*|//)\s*(?:\(?\s*\d+(?:\.\d+)?(?:\s*[\+\-\*/%]\s*\d+(?:\.\d+)?)*\s*\)?)+)"
)
_UNSAFE_MATH_RE = re.compile(r"(__import__|open\s*\(|os\.|eval\s*\(|exec\s*\(|getattr\s*\()", re.IGNORECASE)


def _extract_memory_facts_from_prompt(prompt: str) -> list[tuple[MemoryCategory, str, str]]:
    """Extract deterministic typed constraints, stack, budget, and preferences."""
    lower = prompt.lower()
    extracted: list[tuple[MemoryCategory, str, str]] = []

    # 1. Monthly budget
    for match in _BUDGET_RE.finditer(prompt):
        raw_num = match.group(1) or match.group(2)
        if raw_num:
            clean_num = raw_num.replace(",", "")
            extracted.append(("budget", "monthly_budget_usd", f"${clean_num}/month"))
            break

    # 2. Latency SLA constraint
    lat_match = _LATENCY_RE.search(prompt)
    if lat_match:
        extracted.append(("constraint", "p99_latency_sla", f"< {lat_match.group(1)}ms"))

    # 3. Scale target
    scale_match = _SCALE_RE.search(prompt)
    if scale_match:
        extracted.append(("constraint", "scale_target", scale_match.group(1).strip()))

    # 4. Runtime stack
    runtime_picks: list[str] = []
    if "python" in lower:
        runtime_picks.append("Python")
    if "fastapi" in lower:
        runtime_picks.append("FastAPI")
    if "rust" in lower:
        runtime_picks.append("Rust")
    if "go " in lower or "golang" in lower:
        runtime_picks.append("Go")
    if runtime_picks:
        extracted.append(("stack", "runtime_stack", " + ".join(runtime_picks)))

    # 5. Cache backend (single-key so switching Redis -> Valkey triggers superseding!)
    cache_candidates = [
        ("valkey", "Valkey"),
        ("dragonfly", "Dragonfly"),
        ("redis", "Redis"),
    ]
    found_caches = [label for kw, label in cache_candidates if kw in lower]
    if len(found_caches) == 1:
        extracted.append(("stack", "cache_backend", found_caches[0]))
    elif len(found_caches) > 1 and ("compare" in lower or "vs" in lower):
        extracted.append(("goal", "evaluation_targets", " vs ".join(found_caches)))

    # 6. Primary database / vector store
    store_candidates = [
        ("pgvector", "PostgreSQL + pgvector"),
        ("postgresql", "PostgreSQL"),
        ("postgres", "PostgreSQL"),
        ("qdrant", "Qdrant"),
        ("milvus", "Milvus"),
        ("sqlite", "SQLite WAL + FTS5"),
        ("clickhouse", "ClickHouse"),
        ("duckdb", "DuckDB"),
    ]
    found_stores: list[str] = []
    for kw, label in store_candidates:
        if kw in lower and label not in found_stores:
            # Avoid adding plain PostgreSQL if PostgreSQL + pgvector already matched
            if label == "PostgreSQL" and "PostgreSQL + pgvector" in found_stores:
                continue
            found_stores.append(label)
    if len(found_stores) == 1:
        extracted.append(("stack", "primary_datastore", found_stores[0]))
    elif len(found_stores) > 1 and ("compare" in lower or "vs" in lower):
        extracted.append(("goal", "comparison_scope", " vs ".join(found_stores)))

    # 7. Preferences
    if "open-source" in lower or "open source" in lower:
        extracted.append(("preference", "licensing_preference", "Permissive open-source license"))
    if "high availability" in lower or " ha " in f" {lower} ":
        extracted.append(("preference", "availability_tier", "High availability required"))

    # 8. Core goal if prompt describes an architecture task (ignore pure guard test prompts)
    if not ("drop table" in lower or "delete from" in lower) and len(prompt.strip()) >= 15:
        if "semantic cache" in lower:
            extracted.append(("goal", "architecture_goal", "Low-latency semantic cache architecture"))
        elif "hybrid" in lower and ("rag" in lower or "rrf" in lower or "search" in lower):
            extracted.append(("goal", "architecture_goal", "Hybrid dense + BM25 RRF retrieval architecture"))
        elif "connection pool" in lower or "concurrency" in lower:
            extracted.append(("goal", "architecture_goal", "Async FastAPI concurrency and connection pooling"))

    return extracted


def _parse_budget_number(facts: list[MemoryFactRecord]) -> Optional[float]:
    for f in facts:
        if f.status == "active" and f.fact_key == "monthly_budget_usd":
            m = re.search(r"(\d+(?:\.\d+)?)", f.fact_value)
            if m:
                return float(m.group(1))
    return None


def _parse_sla_ms(facts: list[MemoryFactRecord]) -> Optional[float]:
    for f in facts:
        if f.status == "active" and f.fact_key == "p99_latency_sla":
            m = re.search(r"(\d+(?:\.\d+)?)", f.fact_value)
            if m:
                return float(m.group(1))
    return None


def _build_catalog_sql(prompt: str, active_facts: list[MemoryFactRecord]) -> str:
    lower = prompt.lower()
    categories: list[str] = []
    if any(k in lower for k in ("cache", "redis", "valkey", "dragonfly")):
        categories.append("'cache'")
    if any(k in lower for k in ("vector", "qdrant", "milvus", "pgvector", "rag", "embedding")):
        categories.extend(["'vector_store'", "'database'"])
    if any(k in lower for k in ("sql", "postgres", "sqlite", "pool", "pgbouncer")):
        categories.append("'database'")
    if any(k in lower for k in ("fastapi", "async", "runtime", "temporal")):
        categories.append("'runtime'")
    if any(k in lower for k in ("gateway", "rate limit", "envoy", "litellm")):
        categories.append("'gateway'")
    if any(k in lower for k in ("kafka", "nats", "queue", "stream")):
        categories.append("'messaging'")
    if any(k in lower for k in ("clickhouse", "duckdb", "analytics", "eval")):
        categories.append("'analytics'")

    # Deduplicate preserving order
    seen_cats: set[str] = set()
    unique_cats: list[str] = []
    for c in categories:
        if c not in seen_cats:
            seen_cats.add(c)
            unique_cats.append(c)

    where_clauses: list[str] = []
    if unique_cats:
        where_clauses.append(f"category IN ({', '.join(unique_cats)})")

    budget = _parse_budget_number(active_facts)
    if budget is not None and not ("compare" in lower or "vs" in lower):
        where_clauses.append(f"monthly_cost_usd <= {int(budget)}")

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    return (
        "SELECT name, category, license, p99_latency_ms, throughput_rps, "
        f"monthly_cost_usd, ha_supported, recommended_use_case FROM catalog_records{where_sql} "
        "ORDER BY p99_latency_ms ASC LIMIT 6"
    )


def _synthesize_contract_payload(
    contract_name: ContractName,
    prompt: str,
    active_facts: list[MemoryFactRecord],
    memory_updates: list[str],
    catalog_rows: list[dict[str, Any]],
    citations: list[RagCitation],
    math_steps: list[dict[str, Any]],
    trigger_repair_demo: bool,
) -> dict[str, Any]:
    cit_ids = [c.chunk_id for c in citations]
    fact_summary_list = [f"{f.fact_key}: {f.fact_value}" for f in active_facts if f.status == "active"]
    budget_num = _parse_budget_number(active_facts)
    sla_num = _parse_sla_ms(active_facts)

    top_row = catalog_rows[0] if catalog_rows else {
        "name": "Valkey 8.0 Cluster",
        "category": "cache",
        "p99_latency_ms": 1.4,
        "throughput_rps": 240000,
        "monthly_cost_usd": 95,
        "recommended_use_case": "Sub-2ms semantic caching under tight budgets.",
    }

    if contract_name == "ActionPlanContract":
        payload: dict[str, Any] = {
            "contract_type": "ActionPlanContract",
            "objective": f"Execute architecture plan for: {prompt[:200]}",
            "architecture_summary": (
                f"Primary stack centers on {top_row['name']} ({top_row.get('p99_latency_ms', 2.0)}ms p99, "
                f"${top_row.get('monthly_cost_usd', 95)}/mo) aligned with {len(active_facts)} active session memory constraint(s) "
                f"and grounded by {', '.join(cit_ids[:3]) or 'corpus evidence'}."
            ),
            "phases": [
                {
                    "phase_name": "Phase 1: Core Infrastructure & Guardrails",
                    "priority": "P0",
                    "steps": [
                        f"Provision {top_row['name']} with bounded connection pool and TTL jitter.",
                        "Enforce read-only SQL catalog allowlisting and AST arithmetic sandboxing.",
                    ],
                    "owner_component": "platform-infra",
                    "verification_gate": f"Verify p99 latency stays below {int(sla_num or 25)}ms under load.",
                },
                {
                    "phase_name": "Phase 2: Grounded Retrieval & Schema Validation",
                    "priority": "P1",
                    "steps": [
                        "Wire hybrid dense NumPy cosine + SQLite FTS5 BM25 RRF fusion (k=60).",
                        "Enable Pydantic v2 contract validation with single-pass automated repair telemetry.",
                    ],
                    "owner_component": "agent-runtime",
                    "verification_gate": "100% of agent turns emit PASS or REPAIRED contracts with stable [chunk_id] citations.",
                },
            ],
            "risks_and_mitigations": [
                {
                    "risk": "Cache stampede or tail latency spike under concurrent hot-key expiry",
                    "severity": "high",
                    "mitigation": "Enable singleflight request coalescing and XFetch probabilistic early refresh.",
                },
                {
                    "risk": "Stale multi-turn constraints leaking into downstream plans",
                    "severity": "medium",
                    "mitigation": "Mark superseded facts inactive in memory_facts during memory_upsert.",
                },
            ],
            "memory_updates_applied": memory_updates or fact_summary_list[:5],
            "grounded_citations": cit_ids,
            "estimated_latency_budget_ms": int(sla_num) if sla_num else int(max(5, round(float(top_row.get("p99_latency_ms", 10)) * 2))),
        }
        if trigger_repair_demo:
            # Deliberately violate min_length & missing risks so emit_structured_output executes real repair!
            payload["objective"] = "Short"
            payload["phases"] = payload["phases"][:1]
            payload["risks_and_mitigations"] = []
        return payload

    if contract_name == "ComparisonMatrixContract":
        options: list[dict[str, Any]] = []
        for idx, row in enumerate(catalog_rows[:4]):
            cost = int(row.get("monthly_cost_usd", 100))
            p99 = float(row.get("p99_latency_ms", 10.0))
            over_budget = budget_num is not None and cost > budget_num
            base_fit = 9.2 - idx * 0.6 - (1.8 if over_budget else 0.0)
            options.append(
                {
                    "name": str(row["name"]),
                    "category": str(row["category"]),
                    "p99_latency_ms": p99,
                    "throughput_rps": int(row.get("throughput_rps", 10000)),
                    "pros": [
                        f"Measured p99 of {p99}ms at ${cost}/mo baseline",
                        str(row.get("recommended_use_case", "Strong production fit"))[:120],
                    ],
                    "tradeoffs": [
                        f"Exceeds ${int(budget_num)}/mo budget" if over_budget else "Requires capacity sizing before peak bursts",
                    ],
                    "fit_score": round(max(1.0, min(10.0, base_fit)), 2),
                }
            )
        while len(options) < 2:
            options.append(
                {
                    "name": "SQLite 3.49 WAL + FTS5",
                    "category": "database",
                    "p99_latency_ms": 2.2,
                    "throughput_rps": 45000,
                    "pros": ["Zero network hop and $15/mo footprint"],
                    "tradeoffs": ["Single-writer node architecture"],
                    "fit_score": 7.6,
                }
            )

        best = max(options, key=lambda o: o["fit_score"])
        payload = {
            "contract_type": "ComparisonMatrixContract",
            "decision_question": f"Which option best satisfies: {prompt[:200]}",
            "evaluation_criteria": [
                "p99 tail latency (ms)",
                "monthly cost vs budget (USD)",
                "throughput headroom (RPS)",
                "operational simplicity",
            ],
            "options": options,
            "recommended_option": best["name"],
            "rationale": (
                f"{best['name']} achieves the highest weighted fit ({best['fit_score']}/10) with {best['p99_latency_ms']}ms p99 latency "
                f"while respecting active SQL memory constraints ({', '.join(fact_summary_list[:3]) or 'baseline defaults'})."
            ),
            "grounded_citations": cit_ids,
        }
        if trigger_repair_demo:
            payload["options"][0]["fit_score"] = 14.5  # Exceeds le=10.0 bound
            payload["rationale"] = "Too short"
        return payload

    # TechnicalBriefContract
    findings = [
        {
            "claim": f"{c.doc_title} ({c.section}): {c.excerpt[:180]}",
            "evidence_source": c.chunk_id,
            "confidence": round(min(0.99, max(0.72, 0.78 + c.dense_score * 0.2)), 3),
        }
        for c in citations[:3]
    ]
    if len(findings) < 2:
        findings.append(
            {
                "claim": f"Catalog telemetry highlights {top_row['name']} at {top_row.get('p99_latency_ms', 2.0)}ms p99.",
                "evidence_source": "catalog_records",
                "confidence": 0.9,
            }
        )
    quant_checks = [
        {
            "label": "Verified calculation",
            "expression": str(m["expression"]),
            "result": float(m["result"]),
        }
        for m in math_steps
        if m.get("allowed") and m.get("result") is not None
    ]
    payload = {
        "contract_type": "TechnicalBriefContract",
        "headline": f"Technical Brief: {top_row['name']} & Grounded Runtime Findings",
        "executive_summary": (
            f"Evaluation across {len(citations)} grounded reference chunks and {len(catalog_rows)} catalog benchmark records "
            f"confirms a viable path within active session constraints ({', '.join(fact_summary_list[:4]) or 'standard baseline'})."
        ),
        "key_findings": findings,
        "constraints_respected": fact_summary_list or ["Read-only SQL allowlist enforced", "AST math sandbox verified"],
        "quantitative_checks": quant_checks,
        "recommended_next_steps": [
            f"Benchmark {top_row['name']} under representative p99 load with singleflight coalescing enabled.",
            "Continue tracking constraint overrides in persistent SQL memory across subsequent turns.",
        ],
        "grounded_citations": cit_ids,
    }
    if trigger_repair_demo:
        payload["headline"] = "Brief"  # Violates min_length=8
        payload["key_findings"] = payload["key_findings"][:1]  # Violates min_length=2
    return payload


def _run_local_deterministic_planner(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    turn_number: int,
    prompt: str,
    active_schema: ContractName,
) -> tuple[str, list[ToolTraceStep], list[RagCitation], Optional[StructuredOutcomeRecord], int]:
    trace: list[ToolTraceStep] = []
    citations: list[RagCitation] = []
    step_idx = 1

    # Step 1: Recall existing persistent SQL memory
    step1, recall_out, _ = _dispatch_tool(
        conn,
        step_index=step_idx,
        tool_name="memory_recall",
        raw_args={"session_id": session_id, "include_superseded": True},
        session_id=session_id,
        turn_number=turn_number,
        collected_citations=citations,
        context_hints={},
    )
    trace.append(step1)
    step_idx += 1

    # Step 2: Extract & upsert any new/mutated facts (automatically superseding conflicts!)
    extracted = _extract_memory_facts_from_prompt(prompt)
    memory_update_notes: list[str] = []
    for category, key, value in extracted:
        step, upsert_out, _ = _dispatch_tool(
            conn,
            step_index=step_idx,
            tool_name="memory_upsert",
            raw_args={
                "session_id": session_id,
                "category": category,
                "fact_key": key,
                "fact_value": value,
                "confidence": 0.94,
                "source_turn": turn_number,
            },
            session_id=session_id,
            turn_number=turn_number,
            collected_citations=citations,
            context_hints={},
        )
        trace.append(step)
        step_idx += 1
        if upsert_out.get("action") == "superseded_and_inserted":
            memory_update_notes.append(
                f"Updated {key}: '{upsert_out.get('previous_value')}' -> '{value}' (previous row superseded)"
            )
        elif upsert_out.get("action") == "inserted":
            memory_update_notes.append(f"Recorded {key}: '{value}'")

    # Reload active facts after upserts
    active_facts = list_memory_facts(conn, session_id, include_superseded=False)

    # Step 3: SQL catalog inspection (and explicit guard test if user entered SQL!)
    lower_prompt = prompt.lower()
    explicit_sql_match = _EXPLICIT_SQL_RE.search(prompt)
    sql_blocked_reason: Optional[str] = None
    catalog_rows: list[dict[str, Any]] = []

    if explicit_sql_match and any(
        kw in lower_prompt for kw in ("sql", "drop ", "delete ", "insert ", "update ", "pragma", "attach", "select ", "memory_facts")
    ):
        probe_sql = explicit_sql_match.group(1).strip()
        probe_step, probe_out, _ = _dispatch_tool(
            conn,
            step_index=step_idx,
            tool_name="sql_inspect_catalog",
            raw_args={"sql": probe_sql},
            session_id=session_id,
            turn_number=turn_number,
            collected_citations=citations,
            context_hints={},
        )
        trace.append(probe_step)
        step_idx += 1
        if probe_out.get("allowed"):
            catalog_rows = list(probe_out.get("rows") or [])
        else:
            sql_blocked_reason = str(probe_out.get("block_reason") or "Blocked by SQL guard")

    if not catalog_rows:
        safe_sql = _build_catalog_sql(prompt, active_facts)
        sql_step, sql_out, _ = _dispatch_tool(
            conn,
            step_index=step_idx,
            tool_name="sql_inspect_catalog",
            raw_args={"sql": safe_sql},
            session_id=session_id,
            turn_number=turn_number,
            collected_citations=citations,
            context_hints={},
        )
        trace.append(sql_step)
        step_idx += 1
        catalog_rows = list(sql_out.get("rows") or [])
        if not catalog_rows:
            fallback_sql = (
                "SELECT name, category, license, p99_latency_ms, throughput_rps, "
                "monthly_cost_usd, ha_supported, recommended_use_case FROM catalog_records "
                "ORDER BY monthly_cost_usd ASC LIMIT 5"
            )
            fb_step, fb_out, _ = _dispatch_tool(
                conn,
                step_index=step_idx,
                tool_name="sql_inspect_catalog",
                raw_args={"sql": fallback_sql},
                session_id=session_id,
                turn_number=turn_number,
                collected_citations=citations,
                context_hints={},
            )
            trace.append(fb_step)
            step_idx += 1
            catalog_rows = list(fb_out.get("rows") or [])

    # Step 4: Safe AST Math Evaluation
    math_results: list[dict[str, Any]] = []
    unsafe_math_match = _UNSAFE_MATH_RE.search(prompt)
    math_match = _MATH_EXPR_RE.search(prompt)
    if unsafe_math_match:
        # Extract from unsafe token to end of expression
        idx_start = unsafe_math_match.start()
        unsafe_expr = prompt[idx_start:].splitlines()[0].strip().rstrip(".,;")
        m_step, m_out, _ = _dispatch_tool(
            conn,
            step_index=step_idx,
            tool_name="safe_math_eval",
            raw_args={"expression": unsafe_expr[:200]},
            session_id=session_id,
            turn_number=turn_number,
            collected_citations=citations,
            context_hints={},
        )
        trace.append(m_step)
        step_idx += 1
        math_results.append(m_out)
    elif math_match:
        expr = math_match.group(1).strip()
        m_step, m_out, _ = _dispatch_tool(
            conn,
            step_index=step_idx,
            tool_name="safe_math_eval",
            raw_args={"expression": expr},
            session_id=session_id,
            turn_number=turn_number,
            collected_citations=citations,
            context_hints={},
        )
        trace.append(m_step)
        step_idx += 1
        math_results.append(m_out)
        if m_out.get("allowed") and m_out.get("result") is not None and "headroom" in lower_prompt:
            hr_expr = f"round({m_out['result']} * 1.15, 2)"
            hr_step, hr_out, _ = _dispatch_tool(
                conn,
                step_index=step_idx,
                tool_name="safe_math_eval",
                raw_args={"expression": hr_expr},
                session_id=session_id,
                turn_number=turn_number,
                collected_citations=citations,
                context_hints={},
            )
            trace.append(hr_step)
            step_idx += 1
            math_results.append(hr_out)
    elif catalog_rows:
        budget_num = _parse_budget_number(active_facts)
        top_cost = int(catalog_rows[0].get("monthly_cost_usd", 95))
        calc_expr = (
            f"{int(budget_num)} - {top_cost}"
            if budget_num is not None
            else f"round({int(catalog_rows[0].get('throughput_rps', 20000))} * 0.85, 0)"
        )
        m_step, m_out, _ = _dispatch_tool(
            conn,
            step_index=step_idx,
            tool_name="safe_math_eval",
            raw_args={"expression": calc_expr},
            session_id=session_id,
            turn_number=turn_number,
            collected_citations=citations,
            context_hints={},
        )
        trace.append(m_step)
        step_idx += 1
        math_results.append(m_out)

    # Step 5: Hybrid RAG Knowledge Search
    memory_context_terms = " ".join(f.fact_value for f in active_facts[:4])
    rag_query = f"{prompt} {memory_context_terms}".strip()[:450]
    rag_step, _, _ = _dispatch_tool(
        conn,
        step_index=step_idx,
        tool_name="rag_search_knowledge",
        raw_args={"query": rag_query, "top_k": 4},
        session_id=session_id,
        turn_number=turn_number,
        collected_citations=citations,
        context_hints={},
    )
    trace.append(rag_step)
    step_idx += 1

    # Step 6: Validate and emit Pydantic v2 structured output (with repair loop support)
    trigger_repair = any(
        kw in lower_prompt for kw in ("schema repair", "validate schema", "test repair", "repair loop", "malformed")
    )
    candidate_payload = _synthesize_contract_payload(
        active_schema,
        prompt,
        active_facts,
        memory_update_notes,
        catalog_rows,
        citations,
        math_results,
        trigger_repair_demo=trigger_repair,
    )
    context_hints = {
        "citations": [c.chunk_id for c in citations],
        "memory_updates": memory_update_notes,
        "constraints": [f"{f.fact_key}={f.fact_value}" for f in active_facts],
    }
    emit_step, emit_out, structured_outcome = _dispatch_tool(
        conn,
        step_index=step_idx,
        tool_name="emit_structured_output",
        raw_args={
            "contract_name": active_schema,
            "candidate_payload": candidate_payload,
            "allow_repair": True,
        },
        session_id=session_id,
        turn_number=turn_number,
        collected_citations=citations,
        context_hints=context_hints,
    )
    trace.append(emit_step)

    # Compose crisp editorial narrative citing [chunk_id] markers and actual tool outputs
    top_cit = citations[0] if citations else None
    second_cit = citations[1] if len(citations) > 1 else None
    top_cat = catalog_rows[0] if catalog_rows else None

    lines: list[str] = []
    if top_cat:
        lines.append(f"### Architectural Recommendation: {top_cat['name']}")
        cit_tag = f" [{top_cit.chunk_id}]" if top_cit else ""
        lines.append(
            f"Based on catalog telemetry and active session constraints, **{top_cat['name']}** "
            f"({top_cat['category']}, p99 **{top_cat['p99_latency_ms']} ms**, "
            f"**{top_cat['throughput_rps']:,} RPS**, **${top_cat['monthly_cost_usd']}/mo**) "
            f"is the strongest fit for this workload.{cit_tag}"
        )
    else:
        lines.append("### Grounded Engineering Analysis")

    if memory_update_notes:
        lines.append("")
        lines.append("**Persistent SQL Memory Updates**")
        for note in memory_update_notes:
            lines.append(f"- {note}")
    elif active_facts:
        lines.append("")
        lines.append(
            "**Active SQL Memory Context**: "
            + ", ".join(f"`{f.fact_key}={f.fact_value}`" for f in active_facts[:5])
        )

    if sql_blocked_reason:
        lines.append("")
        lines.append(
            f"**SQL Security Guard Triggered (`BLOCKED`)**: {sql_blocked_reason} "
            f"Read-only fallback queries remain restricted exclusively to `catalog_records`."
            + (f" [{second_cit.chunk_id}]" if second_cit else "")
        )

    if catalog_rows and len(catalog_rows) > 1:
        lines.append("")
        lines.append("**Catalog Benchmark Comparison**")
        for row in catalog_rows[:3]:
            lines.append(
                f"- **{row['name']}** (`{row['license']}`): `{row['p99_latency_ms']} ms` p99, "
                f"`{row['throughput_rps']:,}` RPS, `${row['monthly_cost_usd']}/mo`"
            )

    if math_results:
        lines.append("")
        lines.append("**Quantitative Verification (`safe_math_eval`)**")
        for mr in math_results:
            if mr.get("allowed"):
                lines.append(f"- `{mr['expression']}` = **{mr['result']}**")
            else:
                lines.append(f"- `BLOCKED`: `{mr['expression']}` ({mr.get('error')})")

    if citations:
        lines.append("")
        lines.append("**Grounded Knowledge Evidence**")
        for c in citations[:3]:
            lines.append(f"- [{c.chunk_id}] **{c.doc_title}** ({c.section}): {c.excerpt}")

    if structured_outcome:
        lines.append("")
        if structured_outcome.repaired:
            lines.append(
                f"**Contract Output (`REPAIRED`)**: `{structured_outcome.contract_name}` caught "
                f"{len(structured_outcome.initial_errors)} initial validation error(s) and converged cleanly on attempt "
                f"{structured_outcome.validation_attempts}."
            )
        else:
            lines.append(
                f"**Contract Output (`{structured_outcome.schema_status}`)**: `{structured_outcome.contract_name}` "
                f"verified on attempt {structured_outcome.validation_attempts}."
            )

    narrative = "\n".join(lines)
    token_estimate = max(120, int((len(prompt.split()) + len(narrative.split())) * 1.45))
    return narrative, trace, citations, structured_outcome, token_estimate


# ---------------------------------------------------------------------------
# Live LLM Tool-Calling Runtime
# ---------------------------------------------------------------------------


def _resolve_llm_config(
    settings: RuntimeSettings,
    *,
    header_api_key: Optional[str],
    header_provider: Optional[str],
    header_model: Optional[str],
    header_base_url: Optional[str],
) -> Optional[LlmConfig]:
    api_key = (header_api_key or "").strip()
    provider = (header_provider or "").strip().lower()
    model = (header_model or "").strip()
    base_url = (header_base_url or "").strip().rstrip("/")

    if api_key:
        if not provider:
            provider = "gemini" if api_key.startswith("AIza") else "openai"
        if not model:
            model = "gemini-2.0-flash" if provider == "gemini" else "gpt-4o-mini"
        if not base_url:
            base_url = (
                "https://generativelanguage.googleapis.com"
                if provider == "gemini"
                else "https://api.openai.com/v1"
            )
        return LlmConfig(provider=provider, api_key=api_key, model=model, base_url=base_url)

    if settings.openai_api_key:
        return LlmConfig(
            provider="openai",
            api_key=settings.openai_api_key,
            model=model or settings.default_model,
            base_url=base_url or settings.default_base_url,
        )
    if settings.gemini_api_key:
        return LlmConfig(
            provider="gemini",
            api_key=settings.gemini_api_key,
            model=model or "gemini-2.0-flash",
            base_url=base_url or "https://generativelanguage.googleapis.com",
        )
    return None


async def _run_live_llm_agent(
    conn: sqlite3.Connection,
    *,
    llm_config: LlmConfig,
    session_id: str,
    turn_number: int,
    prompt: str,
    active_schema: ContractName,
) -> tuple[str, list[ToolTraceStep], list[RagCitation], Optional[StructuredOutcomeRecord], int]:
    tools = get_llm_tool_declarations()
    history_rows = list_messages(conn, session_id)[-6:]
    schema_json = json.dumps(CONTRACT_MODELS[active_schema].model_json_schema())

    system_prompt = (
        "You are ToolWeave, a precision stateful systems engineering runtime.\n"
        f"Active session_id: '{session_id}'. Current turn: {turn_number}.\n"
        f"Required output Pydantic contract: {active_schema}.\n"
        f"Contract JSON schema: {schema_json}\n\n"
        "Instructions:\n"
        "1. First call memory_recall to read active SQL constraints.\n"
        "2. Call memory_upsert for any new or changed stack, budget, constraint, preference, or goal facts.\n"
        "3. Use sql_inspect_catalog (table catalog_records), safe_math_eval, and rag_search_knowledge to gather grounded data.\n"
        f"4. Call emit_structured_output with contract_name='{active_schema}' before your final reply.\n"
        "5. Cite retrieved evidence inline using exact [chunk_id] brackets."
    )

    trace: list[ToolTraceStep] = []
    citations: list[RagCitation] = []
    structured_outcome: Optional[StructuredOutcomeRecord] = None
    total_tokens = 0
    final_text = ""

    if llm_config.provider == "gemini":
        contents: list[dict[str, Any]] = []
        for msg in history_rows:
            if msg.role in ("user", "assistant"):
                contents.append(
                    {
                        "role": "model" if msg.role == "assistant" else "user",
                        "parts": [{"text": msg.content[:1500]}],
                    }
                )
        contents.append({"role": "user", "parts": [{"text": prompt}]})

        for _ in range(6):
            turn = await call_gemini(llm_config, system_prompt, contents, tools)
            total_tokens += turn.total_tokens
            if not turn.tool_calls:
                final_text = turn.content
                break

            model_parts: list[dict[str, Any]] = []
            if turn.content:
                model_parts.append({"text": turn.content})
            response_parts: list[dict[str, Any]] = []
            for tc in turn.tool_calls:
                model_parts.append({"functionCall": {"name": tc.name, "args": tc.arguments}})
                step, out_dict, outcome = _dispatch_tool(
                    conn,
                    step_index=len(trace) + 1,
                    tool_name=tc.name,
                    raw_args=tc.arguments,
                    session_id=session_id,
                    turn_number=turn_number,
                    collected_citations=citations,
                    context_hints={"citations": [c.chunk_id for c in citations]},
                )
                trace.append(step)
                if outcome is not None:
                    structured_outcome = outcome
                response_parts.append(
                    {"functionResponse": {"name": tc.name, "response": out_dict}}
                )
            contents.append({"role": "model", "parts": model_parts})
            contents.append({"role": "user", "parts": response_parts})
    else:
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for msg in history_rows:
            if msg.role in ("user", "assistant"):
                messages.append({"role": msg.role, "content": msg.content[:1500]})
        messages.append({"role": "user", "content": prompt})

        for _ in range(6):
            turn = await call_openai_compatible(llm_config, messages, tools)
            total_tokens += turn.total_tokens
            if not turn.tool_calls:
                final_text = turn.content
                break

            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": turn.content or None,
                "tool_calls": [
                    {
                        "id": tc.call_id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                    }
                    for tc in turn.tool_calls
                ],
            }
            messages.append(assistant_msg)
            for tc in turn.tool_calls:
                step, out_dict, outcome = _dispatch_tool(
                    conn,
                    step_index=len(trace) + 1,
                    tool_name=tc.name,
                    raw_args=tc.arguments,
                    session_id=session_id,
                    turn_number=turn_number,
                    collected_citations=citations,
                    context_hints={"citations": [c.chunk_id for c in citations]},
                )
                trace.append(step)
                if outcome is not None:
                    structured_outcome = outcome
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.call_id,
                        "content": json.dumps(out_dict),
                    }
                )

    if structured_outcome is None:
        active_facts = list_memory_facts(conn, session_id, include_superseded=False)
        fallback_payload = _synthesize_contract_payload(
            active_schema,
            prompt,
            active_facts,
            [],
            [],
            citations,
            [],
            trigger_repair_demo=False,
        )
        emit_step, _, outcome = _dispatch_tool(
            conn,
            step_index=len(trace) + 1,
            tool_name="emit_structured_output",
            raw_args={
                "contract_name": active_schema,
                "candidate_payload": fallback_payload,
                "allow_repair": True,
            },
            session_id=session_id,
            turn_number=turn_number,
            collected_citations=citations,
            context_hints={"citations": [c.chunk_id for c in citations]},
        )
        trace.append(emit_step)
        structured_outcome = outcome

    if not final_text.strip():
        final_text = "Completed live tool execution trace and validated structured output contract."
    return final_text, trace, citations, structured_outcome, max(total_tokens, 250)


# ---------------------------------------------------------------------------
# Public Agent Execution Entrypoint
# ---------------------------------------------------------------------------


async def execute_agent_turn(
    conn: sqlite3.Connection,
    request: AgentRunRequest,
    *,
    header_api_key: Optional[str] = None,
    header_provider: Optional[str] = None,
    header_model: Optional[str] = None,
    header_base_url: Optional[str] = None,
) -> AgentRunResponse:
    t0 = time.perf_counter()
    settings = get_settings()

    session = get_session(conn, request.session_id) if request.session_id else None
    if session is None:
        auto_title = request.message.strip().splitlines()[0][:58] or "Architecture Session"
        session = create_session(
            conn,
            title=auto_title,
            active_schema=request.active_schema or "ActionPlanContract",
            session_id=request.session_id,
        )

    active_schema: ContractName = request.active_schema or session.active_schema
    if session.message_count == 0 and session.title.startswith(("Untitled", "New Architecture")):
        derived_title = request.message.strip().splitlines()[0][:58]
        update_session_metadata(conn, session.session_id, title=derived_title, active_schema=active_schema)
    elif request.active_schema and request.active_schema != session.active_schema:
        update_session_metadata(conn, session.session_id, active_schema=active_schema)

    turn_number = count_user_turns(conn, session.session_id) + 1
    user_msg = insert_message(
        conn,
        session_id=session.session_id,
        role="user",
        content=request.message.strip(),
        runtime_mode="User Input",
        latency_ms=0.0,
    )

    llm_config = _resolve_llm_config(
        settings,
        header_api_key=header_api_key,
        header_provider=header_provider,
        header_model=header_model,
        header_base_url=header_base_url,
    )

    runtime_mode = "Local Deterministic Planner"
    if llm_config is not None:
        try:
            runtime_mode = f"Live LLM Provider ({llm_config.provider}:{llm_config.model})"
            content, trace, citations, structured_output, tokens = await _run_live_llm_agent(
                conn,
                llm_config=llm_config,
                session_id=session.session_id,
                turn_number=turn_number,
                prompt=request.message.strip(),
                active_schema=active_schema,
            )
        except Exception as exc:
            # Surface provider failure transparently, then fall back to deterministic execution
            content, trace, citations, structured_output, tokens = _run_local_deterministic_planner(
                conn,
                session_id=session.session_id,
                turn_number=turn_number,
                prompt=request.message.strip(),
                active_schema=active_schema,
            )
            runtime_mode = f"Local Deterministic Planner (fallback after {llm_config.provider} error)"
            content = (
                f"> **Live LLM Provider Notice**: `{llm_config.provider}:{llm_config.model}` "
                f"returned an error (`{str(exc)[:140]}`). Executed cleanly on Local Deterministic Planner.\n\n{content}"
            )
    else:
        content, trace, citations, structured_output, tokens = _run_local_deterministic_planner(
            conn,
            session_id=session.session_id,
            turn_number=turn_number,
            prompt=request.message.strip(),
            active_schema=active_schema,
        )

    total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    update_session_metadata(conn, session.session_id, add_tokens=tokens)

    assistant_msg = insert_message(
        conn,
        session_id=session.session_id,
        role="assistant",
        content=content,
        trace=trace,
        structured_output=structured_output,
        citations=citations,
        runtime_mode=runtime_mode,
        latency_ms=total_latency_ms,
    )

    updated_session = get_session(conn, session.session_id)
    assert updated_session is not None
    all_facts = list_memory_facts(conn, session.session_id, include_superseded=True)

    return AgentRunResponse(
        session=updated_session,
        user_message=user_msg,
        assistant_message=assistant_msg,
        memory_facts=all_facts,
    )
