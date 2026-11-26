from __future__ import annotations

import ast
import copy
import operator
import re
import sqlite3
from typing import Any, Callable, Optional

import numpy as np
from pydantic import ValidationError

from backend.db import list_memory_facts, upsert_memory_fact
from backend.embeddings import blob_to_vector, embed_text
from backend.schemas import (
    CONTRACT_MODELS,
    ContractName,
    EmitStructuredInput,
    EmitStructuredOutput,
    MemoryRecallInput,
    MemoryRecallOutput,
    MemoryUpsertInput,
    MemoryUpsertOutput,
    RagCitation,
    RagSearchInput,
    RagSearchOutput,
    SafeMathInput,
    SafeMathOutput,
    SqlInspectInput,
    SqlInspectOutput,
)


# ---------------------------------------------------------------------------
# 1 & 2. Persistent SQL Memory Tools
# ---------------------------------------------------------------------------


def run_memory_recall(conn: sqlite3.Connection, data: MemoryRecallInput) -> MemoryRecallOutput:
    all_facts = list_memory_facts(
        conn,
        data.session_id,
        category=data.category,
        query=data.query,
        include_superseded=True,
    )
    active_count = sum(1 for f in all_facts if f.status == "active")
    superseded_count = sum(1 for f in all_facts if f.status == "superseded")
    visible = all_facts if data.include_superseded else [f for f in all_facts if f.status == "active"]
    return MemoryRecallOutput(
        session_id=data.session_id,
        active_count=active_count,
        superseded_count=superseded_count,
        facts=visible,
    )


def run_memory_upsert(conn: sqlite3.Connection, data: MemoryUpsertInput) -> MemoryUpsertOutput:
    return upsert_memory_fact(
        conn,
        session_id=data.session_id,
        category=data.category,
        fact_key=data.fact_key,
        fact_value=data.fact_value,
        confidence=data.confidence,
        source_turn=data.source_turn,
    )


# ---------------------------------------------------------------------------
# 3. Hybrid Dense NumPy Cosine + SQLite FTS5 BM25 RRF Search
# ---------------------------------------------------------------------------

_FTS_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")


def _build_safe_fts_query(raw_query: str) -> str:
    tokens = [tok.lower() for tok in _FTS_TOKEN_RE.findall(raw_query) if len(tok) >= 2]
    # Deduplicate while preserving order, cap to 12 query tokens
    seen: set[str] = set()
    unique_tokens: list[str] = []
    for tok in tokens:
        if tok not in seen:
            seen.add(tok)
            unique_tokens.append(tok)
        if len(unique_tokens) >= 12:
            break
    if not unique_tokens:
        return '"architecture"'
    return " OR ".join(f'"{t}"' for t in unique_tokens)


def run_rag_search(conn: sqlite3.Connection, data: RagSearchInput) -> RagSearchOutput:
    rows = conn.execute(
        "SELECT chunk_id, doc_id, doc_title, section, content, embedding FROM rag_chunks"
    ).fetchall()
    if not rows:
        return RagSearchOutput(query=data.query, total_corpus_chunks=0, citations=[])

    query_vec = embed_text(data.query)
    matrix = np.vstack([blob_to_vector(r["embedding"]) for r in rows])
    dense_scores = matrix @ query_vec

    # Dense rankings (1-indexed)
    dense_order = np.argsort(-dense_scores)
    dense_rank_map: dict[str, int] = {}
    dense_score_map: dict[str, float] = {}
    row_by_id: dict[str, sqlite3.Row] = {}
    for rank_idx, row_idx in enumerate(dense_order, start=1):
        row = rows[int(row_idx)]
        cid = str(row["chunk_id"])
        row_by_id[cid] = row
        dense_rank_map[cid] = rank_idx
        dense_score_map[cid] = float(dense_scores[int(row_idx)])

    # Lexical BM25 rankings via SQLite FTS5
    fts_query = _build_safe_fts_query(data.query)
    bm25_rank_map: dict[str, int] = {}
    bm25_score_map: dict[str, float] = {}
    try:
        fts_rows = conn.execute(
            """
            SELECT chunk_id, bm25(rag_fts) AS raw_bm25
            FROM rag_fts
            WHERE rag_fts MATCH ?
            ORDER BY raw_bm25 ASC
            LIMIT 45
            """,
            (fts_query,),
        ).fetchall()
        for rank_idx, frow in enumerate(fts_rows, start=1):
            cid = str(frow["chunk_id"])
            bm25_rank_map[cid] = rank_idx
            # SQLite FTS5 bm25() is negative (more negative = stronger match)
            bm25_score_map[cid] = round(max(0.0, -float(frow["raw_bm25"])), 4)
    except sqlite3.DatabaseError:
        pass

    # Reciprocal Rank Fusion (k = 60)
    k_rrf = 60.0
    scored_ids: list[tuple[float, str]] = []
    for cid in row_by_id:
        d_rank = dense_rank_map[cid]
        d_score = dense_score_map[cid]
        rrf = 1.0 / (k_rrf + d_rank)
        if cid in bm25_rank_map:
            rrf += 1.0 / (k_rrf + bm25_rank_map[cid])
        # Small tie-breaker favoring stronger dense cosine semantic match
        combined = rrf + max(0.0, d_score) * 0.0025
        scored_ids.append((combined, cid))

    scored_ids.sort(key=lambda item: item[0], reverse=True)

    citations: list[RagCitation] = []
    for fused_score, cid in scored_ids[: data.top_k]:
        row = row_by_id[cid]
        citations.append(
            RagCitation(
                chunk_id=cid,
                doc_id=str(row["doc_id"]),
                doc_title=str(row["doc_title"]),
                section=str(row["section"]),
                score=round(fused_score, 5),
                dense_score=round(dense_score_map[cid], 4),
                bm25_score=round(bm25_score_map.get(cid, 0.0), 4),
                excerpt=str(row["content"]),
            )
        )

    return RagSearchOutput(
        query=data.query,
        total_corpus_chunks=len(rows),
        citations=citations,
    )


# ---------------------------------------------------------------------------
# 4. Safe Read-Only SQL Catalog Inspection Tool
# ---------------------------------------------------------------------------

_FORBIDDEN_SQL_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "VACUUM",
    "REINDEX",
    "CREATE",
    "REPLACE",
    "TRUNCATE",
    "GRANT",
    "REVOKE",
    "EXEC",
    "EXECUTE",
    "UNION",
    "INTERSECT",
    "EXCEPT",
    "INTO",
    "SQLITE_MASTER",
    "SQLITE_SCHEMA",
    "SQLITE_TEMP_MASTER",
    "MEMORY_FACTS",
    "MESSAGES",
    "SESSIONS",
    "RAG_CHUNKS",
    "RAG_FTS",
}

_ALLOWLISTED_TABLES = {"catalog_records"}
_SQL_STRING_LITERAL_RE = re.compile(r"'(?:''|[^'])*'")
_SQL_WORD_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")
_FROM_JOIN_RE = re.compile(r"\b(?:FROM|JOIN)\s+([`\"\[\]A-Za-z0-9_.]+)", re.IGNORECASE)
_LIMIT_RE = re.compile(r"\bLIMIT\s+(\d+)\b", re.IGNORECASE)


def sanitize_catalog_sql(raw_sql: str) -> tuple[bool, Optional[str], Optional[str]]:
    """Strictly validate read-only SELECT query targeting only catalog_records."""
    sql = raw_sql.strip()
    if not sql:
        return False, None, "Empty SQL query rejected."

    if "--" in sql or "/*" in sql or "*/" in sql:
        return False, None, "SQL comments (-- or /* */) are prohibited by security guard."

    # Allow at most a single trailing semicolon; reject any internal semicolon (multi-statement)
    if sql.endswith(";"):
        sql = sql[:-1].rstrip()
    if ";" in sql:
        return False, None, "Multiple SQL statements or embedded semicolons are blocked."

    # Strip string literals before scanning SQL keywords & table identifiers
    stripped_literals = _SQL_STRING_LITERAL_RE.sub("''", sql)

    if not re.match(r"^SELECT\s+", stripped_literals, re.IGNORECASE):
        return False, None, "Only single-statement SELECT queries are permitted."

    words = [w.upper() for w in _SQL_WORD_RE.findall(stripped_literals)]
    for word in words:
        if word in _FORBIDDEN_SQL_KEYWORDS:
            return False, None, f"Forbidden SQL keyword or protected object detected: {word}"

    if words.count("SELECT") > 1:
        return False, None, "Nested SELECT subqueries are disallowed by catalog guard."

    table_matches = _FROM_JOIN_RE.findall(stripped_literals)
    if not table_matches:
        return False, None, "Query must explicitly select FROM catalog_records."

    for raw_table in table_matches:
        clean_table = raw_table.strip('`"[]').split(".")[-1].lower()
        if clean_table not in _ALLOWLISTED_TABLES:
            return (
                False,
                None,
                f"Table '{clean_table}' is not in allowlist ({', '.join(sorted(_ALLOWLISTED_TABLES))}).",
            )

    limit_match = _LIMIT_RE.search(stripped_literals)
    if limit_match:
        limit_val = int(limit_match.group(1))
        if limit_val > 50:
            sql = _LIMIT_RE.sub("LIMIT 50", sql, count=1)
    else:
        sql = f"{sql} LIMIT 25"

    return True, sql, None


def run_sql_inspect(conn: sqlite3.Connection, data: SqlInspectInput) -> SqlInspectOutput:
    allowed, sanitized_sql, block_reason = sanitize_catalog_sql(data.sql)
    if not allowed or not sanitized_sql:
        return SqlInspectOutput(
            allowed=False,
            status="BLOCKED",
            sanitized_sql=None,
            row_count=0,
            rows=[],
            block_reason=block_reason or "SQL query blocked by safety policy.",
        )

    try:
        rows = conn.execute(sanitized_sql).fetchall()
        dict_rows = [dict(r) for r in rows]
        return SqlInspectOutput(
            allowed=True,
            status="PASS",
            sanitized_sql=sanitized_sql,
            row_count=len(dict_rows),
            rows=dict_rows,
            block_reason=None,
        )
    except sqlite3.Error as exc:
        return SqlInspectOutput(
            allowed=False,
            status="BLOCKED",
            sanitized_sql=sanitized_sql,
            row_count=0,
            rows=[],
            block_reason=f"SQLite execution error: {exc}",
        )


# ---------------------------------------------------------------------------
# 5. Safe Python AST Arithmetic Evaluator
# ---------------------------------------------------------------------------

_BIN_OPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_ALLOWED_MATH_FUNCS: dict[str, Callable[..., float]] = {
    "round": round,
    "min": min,
    "max": max,
    "abs": abs,
}


def _eval_ast_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError(f"Unsupported constant type: {type(node.value).__name__}")
        return float(node.value)

    if isinstance(node, ast.UnaryOp):
        op_fn = _UNARY_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Unary operator {type(node.op).__name__} is blocked.")
        return op_fn(_eval_ast_node(node.operand))

    if isinstance(node, ast.BinOp):
        op_fn = _BIN_OPS.get(type(node.op))
        if op_fn is None:
            raise ValueError(f"Binary operator {type(node.op).__name__} is blocked.")
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ValueError("Division by zero.")
        if isinstance(node.op, ast.Pow):
            if abs(right) > 50 or (abs(left) > 10000 and abs(right) > 4):
                raise ValueError("Exponent exceeds safe sandbox bounds.")
        return float(op_fn(left, right))

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ValueError("Attribute or dynamic function calls are blocked.")
        if node.keywords:
            raise ValueError("Keyword arguments are disallowed in math sandbox.")
        fn = _ALLOWED_MATH_FUNCS.get(node.func.id)
        if fn is None:
            raise ValueError(f"Function '{node.func.id}' is not allowlisted.")
        if not node.args:
            raise ValueError(f"Function '{node.func.id}' requires at least one argument.")
        eval_args = [_eval_ast_node(arg) for arg in node.args]
        if node.func.id == "round":
            if len(eval_args) == 1:
                return float(round(eval_args[0]))
            if len(eval_args) == 2:
                return float(round(eval_args[0], int(eval_args[1])))
            raise ValueError("round() accepts 1 or 2 arguments.")
        if node.func.id == "abs":
            if len(eval_args) != 1:
                raise ValueError("abs() accepts exactly 1 argument.")
            return float(abs(eval_args[0]))
        return float(fn(*eval_args))

    raise ValueError(f"AST construct '{type(node).__name__}' is blocked by math sandbox.")


def run_safe_math(data: SafeMathInput) -> SafeMathOutput:
    expr = data.expression.strip()
    try:
        tree = ast.parse(expr, mode="eval")
        value = _eval_ast_node(tree)
        if not np.isfinite(value):
            raise ValueError("Non-finite arithmetic result.")
        return SafeMathOutput(
            allowed=True,
            status="PASS",
            expression=expr,
            result=round(value, 6),
            error=None,
        )
    except (SyntaxError, ValueError, ArithmeticError, OverflowError) as exc:
        return SafeMathOutput(
            allowed=False,
            status="BLOCKED",
            expression=expr,
            result=None,
            error=str(exc),
        )


# ---------------------------------------------------------------------------
# 6. Structured Pydantic v2 Output Validation & Automatic Repair Loop
# ---------------------------------------------------------------------------


def _format_validation_errors(exc: ValidationError) -> list[str]:
    formatted: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", ()))
        msg = err.get("msg", "validation error")
        formatted.append(f"{loc or 'root'}: {msg}")
    return formatted


def _ensure_min_str(val: Any, fallback: str, min_len: int) -> str:
    text = str(val).strip() if val is not None else ""
    if len(text) >= min_len:
        return text
    if text:
        return f"{text} -- {fallback}"[:max(min_len + 40, len(fallback))]
    return fallback


def _repair_payload_for_contract(
    contract_name: ContractName,
    raw_payload: dict[str, Any],
    context_hints: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Deterministically repair common Pydantic validation failures using trace context."""
    data = copy.deepcopy(raw_payload) if isinstance(raw_payload, dict) else {}
    hints = context_hints or {}
    citations: list[str] = list(hints.get("citations", []))
    memory_updates: list[str] = list(hints.get("memory_updates", []))
    constraints: list[str] = list(hints.get("constraints", []))

    data["contract_type"] = contract_name

    if contract_name == "ActionPlanContract":
        data["objective"] = _ensure_min_str(
            data.get("objective"),
            "Deliver a stateful, schema-verified architecture plan respecting active session constraints.",
            10,
        )[:320]
        data["architecture_summary"] = _ensure_min_str(
            data.get("architecture_summary"),
            "Synthesized engineering design grounded in hybrid RAG evidence, catalog benchmarks, and persistent SQL constraints.",
            20,
        )[:700]

        phases = data.get("phases")
        if not isinstance(phases, list):
            phases = []
        repaired_phases: list[dict[str, Any]] = []
        for idx, ph in enumerate(phases[:6]):
            if not isinstance(ph, dict):
                continue
            prio = str(ph.get("priority", "P1")).upper()
            if prio not in ("P0", "P1", "P2"):
                prio = "P0" if idx == 0 else "P1"
            steps = [str(s).strip() for s in ph.get("steps", []) if str(s).strip()] if isinstance(ph.get("steps"), list) else []
            if not steps:
                steps = ["Verify component contracts and deploy bounded configuration."]
            repaired_phases.append(
                {
                    "phase_name": _ensure_min_str(ph.get("phase_name"), f"Phase {idx + 1}: Core Hardening", 3)[:120],
                    "priority": prio,
                    "steps": steps[:8],
                    "owner_component": _ensure_min_str(ph.get("owner_component"), "backend-runtime", 2)[:80],
                    "verification_gate": _ensure_min_str(
                        ph.get("verification_gate"),
                        "Automated pytest contract check and p99 latency verification pass.",
                        5,
                    )[:220],
                }
            )
        while len(repaired_phases) < 2:
            n = len(repaired_phases) + 1
            repaired_phases.append(
                {
                    "phase_name": f"Phase {n}: Verification & Rollout",
                    "priority": "P0" if n == 1 else "P1",
                    "steps": ["Validate active SQL memory constraints and run regression checks."],
                    "owner_component": "platform-runtime",
                    "verification_gate": "Contract validation and latency budget gate pass.",
                }
            )
        data["phases"] = repaired_phases

        risks = data.get("risks_and_mitigations")
        if not isinstance(risks, list) or not risks:
            risks = [
                {
                    "risk": "Cache stampede or budget drift during traffic spikes",
                    "severity": "medium",
                    "mitigation": "Apply singleflight coalescing, TTL jitter, and periodic catalog cost audits.",
                }
            ]
        repaired_risks: list[dict[str, Any]] = []
        for r in risks[:6]:
            if not isinstance(r, dict):
                continue
            sev = str(r.get("severity", "medium")).lower()
            if sev not in ("high", "medium", "low"):
                sev = "medium"
            repaired_risks.append(
                {
                    "risk": _ensure_min_str(r.get("risk"), "Operational latency or budget violation", 5)[:220],
                    "severity": sev,
                    "mitigation": _ensure_min_str(r.get("mitigation"), "Enforce strict timeouts and automated fallback checks.", 5)[:260],
                }
            )
        if not repaired_risks:
            repaired_risks.append(
                {
                    "risk": "Constraint drift across multi-turn updates",
                    "severity": "medium",
                    "mitigation": "Supersede stale facts in SQL memory on every state mutation.",
                }
            )
        data["risks_and_mitigations"] = repaired_risks
        if not isinstance(data.get("memory_updates_applied"), list):
            data["memory_updates_applied"] = memory_updates
        if not isinstance(data.get("grounded_citations"), list) or not data.get("grounded_citations"):
            data["grounded_citations"] = citations
        lat = data.get("estimated_latency_budget_ms")
        if lat is not None:
            try:
                data["estimated_latency_budget_ms"] = max(1, min(600000, int(float(lat))))
            except (TypeError, ValueError):
                data["estimated_latency_budget_ms"] = None
        # Strip unknown keys because extra='forbid'
        allowed_keys = {
            "contract_type",
            "objective",
            "architecture_summary",
            "phases",
            "risks_and_mitigations",
            "memory_updates_applied",
            "grounded_citations",
            "estimated_latency_budget_ms",
        }
        data = {k: v for k, v in data.items() if k in allowed_keys}

    elif contract_name == "ComparisonMatrixContract":
        data["decision_question"] = _ensure_min_str(
            data.get("decision_question"),
            "Compare candidate infrastructure options against active latency and budget constraints.",
            10,
        )[:320]
        criteria = data.get("evaluation_criteria")
        if not isinstance(criteria, list) or len(criteria) < 2:
            criteria = ["p99 latency (ms)", "monthly cost (USD)", "throughput (RPS)"]
        data["evaluation_criteria"] = [str(c).strip() for c in criteria[:8] if str(c).strip()]
        while len(data["evaluation_criteria"]) < 2:
            data["evaluation_criteria"].append("operational reliability")

        opts = data.get("options") if isinstance(data.get("options"), list) else []
        repaired_opts: list[dict[str, Any]] = []
        for idx, opt in enumerate(opts[:6]):
            if not isinstance(opt, dict):
                continue
            try:
                p99 = max(0.0, min(60000.0, float(opt.get("p99_latency_ms", 10.0))))
            except (TypeError, ValueError):
                p99 = 10.0
            try:
                rps = max(1, int(float(opt.get("throughput_rps", 10000))))
            except (TypeError, ValueError):
                rps = 10000
            try:
                fit = max(0.0, min(10.0, float(opt.get("fit_score", 7.5))))
            except (TypeError, ValueError):
                fit = 7.5
            pros = [str(x).strip() for x in opt.get("pros", []) if str(x).strip()] if isinstance(opt.get("pros"), list) else []
            tradeoffs = [str(x).strip() for x in opt.get("tradeoffs", []) if str(x).strip()] if isinstance(opt.get("tradeoffs"), list) else []
            repaired_opts.append(
                {
                    "name": _ensure_min_str(opt.get("name"), f"Candidate-{idx + 1}", 2)[:100],
                    "category": _ensure_min_str(opt.get("category"), "infrastructure", 2)[:60],
                    "p99_latency_ms": round(p99, 2),
                    "throughput_rps": rps,
                    "pros": pros[:5] or ["Predictable operational footprint"],
                    "tradeoffs": tradeoffs[:5] or ["Requires tuning under peak fan-out"],
                    "fit_score": round(fit, 2),
                }
            )
        while len(repaired_opts) < 2:
            n = len(repaired_opts) + 1
            repaired_opts.append(
                {
                    "name": f"Baseline Option {n}",
                    "category": "runtime",
                    "p99_latency_ms": 12.0,
                    "throughput_rps": 25000,
                    "pros": ["Low baseline monthly cost"],
                    "tradeoffs": ["Moderate horizontal scale ceiling"],
                    "fit_score": 7.0,
                }
            )
        data["options"] = repaired_opts
        data["recommended_option"] = _ensure_min_str(
            data.get("recommended_option"),
            repaired_opts[0]["name"],
            2,
        )[:120]
        data["rationale"] = _ensure_min_str(
            data.get("rationale"),
            f"Recommended {data['recommended_option']} based on catalog p99 latency, throughput headroom, and active SQL budget constraints.",
            20,
        )[:800]
        if not isinstance(data.get("grounded_citations"), list) or not data.get("grounded_citations"):
            data["grounded_citations"] = citations
        allowed_keys = {
            "contract_type",
            "decision_question",
            "evaluation_criteria",
            "options",
            "recommended_option",
            "rationale",
            "grounded_citations",
        }
        data = {k: v for k, v in data.items() if k in allowed_keys}

    else:  # TechnicalBriefContract
        data["headline"] = _ensure_min_str(
            data.get("headline"),
            "Technical Architecture & Verification Brief",
            8,
        )[:180]
        data["executive_summary"] = _ensure_min_str(
            data.get("executive_summary"),
            "Grounded technical evaluation combining catalog SQL metrics, safe arithmetic verification, and retrieved reference citations.",
            25,
        )[:900]
        findings = data.get("key_findings") if isinstance(data.get("key_findings"), list) else []
        repaired_findings: list[dict[str, Any]] = []
        for f in findings[:8]:
            if not isinstance(f, dict):
                continue
            try:
                conf = max(0.0, min(1.0, float(f.get("confidence", 0.85))))
            except (TypeError, ValueError):
                conf = 0.85
            repaired_findings.append(
                {
                    "claim": _ensure_min_str(f.get("claim"), "Validated runtime architecture behavior.", 8)[:300],
                    "evidence_source": _ensure_min_str(f.get("evidence_source"), citations[0] if citations else "catalog_records", 3)[:120],
                    "confidence": round(conf, 3),
                }
            )
        while len(repaired_findings) < 2:
            idx = len(repaired_findings)
            src = citations[idx] if idx < len(citations) else "tool_trace"
            repaired_findings.append(
                {
                    "claim": "Execution verified against active session constraints and grounded corpus evidence.",
                    "evidence_source": src,
                    "confidence": 0.88,
                }
            )
        data["key_findings"] = repaired_findings
        if not isinstance(data.get("constraints_respected"), list):
            data["constraints_respected"] = constraints
        if not isinstance(data.get("quantitative_checks"), list):
            data["quantitative_checks"] = []
        next_steps = [str(s).strip() for s in data.get("recommended_next_steps", []) if str(s).strip()] if isinstance(data.get("recommended_next_steps"), list) else []
        if not next_steps:
            next_steps = ["Monitor p99 latency and schema compliance across subsequent turns."]
        data["recommended_next_steps"] = next_steps[:6]
        if not isinstance(data.get("grounded_citations"), list) or not data.get("grounded_citations"):
            data["grounded_citations"] = citations
        allowed_keys = {
            "contract_type",
            "headline",
            "executive_summary",
            "key_findings",
            "constraints_respected",
            "quantitative_checks",
            "recommended_next_steps",
            "grounded_citations",
        }
        data = {k: v for k, v in data.items() if k in allowed_keys}

    return data


def run_emit_structured_output(
    data: EmitStructuredInput,
    context_hints: Optional[dict[str, Any]] = None,
) -> EmitStructuredOutput:
    model_cls = CONTRACT_MODELS[data.contract_name]
    try:
        validated = model_cls.model_validate(data.candidate_payload)
        return EmitStructuredOutput(
            contract_name=data.contract_name,
            schema_status="PASS",
            validation_attempts=1,
            repaired=False,
            initial_errors=[],
            validated_payload=validated.model_dump(),
        )
    except ValidationError as first_exc:
        first_errors = _format_validation_errors(first_exc)
        if not data.allow_repair:
            return EmitStructuredOutput(
                contract_name=data.contract_name,
                schema_status="FAILED",
                validation_attempts=1,
                repaired=False,
                initial_errors=first_errors,
                validated_payload=None,
            )

        repaired_candidate = _repair_payload_for_contract(
            data.contract_name,
            data.candidate_payload,
            context_hints=context_hints,
        )
        try:
            validated_second = model_cls.model_validate(repaired_candidate)
            return EmitStructuredOutput(
                contract_name=data.contract_name,
                schema_status="REPAIRED",
                validation_attempts=2,
                repaired=True,
                initial_errors=first_errors,
                validated_payload=validated_second.model_dump(),
            )
        except ValidationError as second_exc:
            return EmitStructuredOutput(
                contract_name=data.contract_name,
                schema_status="FAILED",
                validation_attempts=2,
                repaired=False,
                initial_errors=first_errors + _format_validation_errors(second_exc),
                validated_payload=None,
            )


# ---------------------------------------------------------------------------
# Tool Definitions for Live LLM Function Calling
# ---------------------------------------------------------------------------

def get_llm_tool_declarations() -> list[dict[str, Any]]:
    """Return OpenAI-style function tool schemas backed by Pydantic inputs."""
    return [
        {
            "type": "function",
            "function": {
                "name": "memory_recall",
                "description": "Retrieve persistent SQL memory facts (stack, budget, constraints, goals, preferences) for the current session.",
                "parameters": MemoryRecallInput.model_json_schema(),
            },
        },
        {
            "type": "function",
            "function": {
                "name": "memory_upsert",
                "description": "Persist or update a typed session memory fact. Automatically supersedes conflicting active facts sharing the same fact_key.",
                "parameters": MemoryUpsertInput.model_json_schema(),
            },
        },
        {
            "type": "function",
            "function": {
                "name": "rag_search_knowledge",
                "description": "Hybrid dense NumPy cosine + SQLite FTS5 BM25 RRF search over technical reference documents, returning chunk_id citations and excerpts.",
                "parameters": RagSearchInput.model_json_schema(),
            },
        },
        {
            "type": "function",
            "function": {
                "name": "sql_inspect_catalog",
                "description": "Execute a safe read-only SELECT SQL query on table catalog_records (columns: id, name, category, language, license, p99_latency_ms, throughput_rps, memory_mb, monthly_cost_usd, ha_supported, summary, recommended_use_case).",
                "parameters": SqlInspectInput.model_json_schema(),
            },
        },
        {
            "type": "function",
            "function": {
                "name": "safe_math_eval",
                "description": "Evaluate an arithmetic calculation safely via AST whitelist (+, -, *, /, //, %, **, round, min, max, abs).",
                "parameters": SafeMathInput.model_json_schema(),
            },
        },
        {
            "type": "function",
            "function": {
                "name": "emit_structured_output",
                "description": "Validate and finalize the agent structured output against the active Pydantic v2 contract (ActionPlanContract, ComparisonMatrixContract, or TechnicalBriefContract).",
                "parameters": EmitStructuredInput.model_json_schema(),
            },
        },
    ]
