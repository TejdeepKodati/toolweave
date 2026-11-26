from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceDocument:
    doc_id: str
    doc_title: str
    sections: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class ChunkSeed:
    chunk_id: str
    doc_id: str
    doc_title: str
    section: str
    chunk_index: int
    token_estimate: int
    content: str


# 18 comprehensive engineering reference documents covering caching, hybrid search,
# RAG grounding, agent evals, SQL query optimization, resilience, rate limiting,
# async Python concurrency, stateful memory, Pydantic repair, AST/SQL safety,
# vector indexing, observability, schema migrations, serverless cold starts,
# multi-tenant cost control, and streaming pipelines.
SOURCE_DOCUMENTS: tuple[SourceDocument, ...] = (
    SourceDocument(
        doc_id="DOC-01",
        doc_title="Distributed Caching & Stampede Prevention",
        sections=(
            (
                "Cache-Aside Architecture & Tail Latency",
                "Cache-aside keeps the primary database authoritative while absorbing read spikes in sub-millisecond memory stores such as Valkey or Redis. In production workloads, setting uniform TTLs without jitter causes synchronized cache expirations that flood origin storage with concurrent rebuild queries and inflate p99 latency beyond SLA thresholds.",
            ),
            (
                "Singleflight Request Coalescing",
                "When a hot key expires under high concurrency, singleflight coalescing collapses thousands of identical origin lookups into one in-flight upstream fetch per worker group. Other callers await the shared future and receive the freshly populated payload without multiplying database CPU utilization or connection pool saturation.",
            ),
            (
                "XFetch Probabilistic Early Expiration",
                "Probabilistic early expiration (XFetch) refreshes items slightly before nominal TTL expiration using remaining lifetime, recomputation duration delta, and an exponential random variate. Active workers proactively recompute near-expiry keys asynchronously while readers continue serving valid cached responses with zero stampede amplification.",
            ),
            (
                "Hot-Key Sharding & Memory Eviction Policies",
                "Extremely skewed keys saturate single-threaded event loops on one shard. Suffixing hot keys with bounded shard indices across nodes distributes read bandwidth, while configuring volatile-lfu eviction and explicit 15 percent TTL jitter protects bounded RAM budgets against sudden working-set growth.",
            ),
            (
                "Semantic Cache Key Canonicalization",
                "For AI prompt and query caching, normalizing whitespace, sorting structured filter parameters, and hashing normalized constraint signatures prevents trivial key misses while keeping lookup latency under 2 ms.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-02",
        doc_title="Hybrid Search & Reciprocal Rank Fusion (RRF)",
        sections=(
            (
                "Why Lexical and Dense Retrieval Complement Each Other",
                "Dense vector embeddings excel at paraphrased intent and semantic similarity, yet routinely underperform on exact identifiers, error codes, version tags, and rare SQL column names. Lexical BM25 engines like SQLite FTS5 or PostgreSQL GIN tsvector preserve exact token precision when paired with dense similarity.",
            ),
            (
                "Reciprocal Rank Fusion Mathematics",
                "Raw cosine similarity scores and BM25 log-odds operate on incompatible scales, making naive linear weighted sums brittle across corpora. Reciprocal Rank Fusion avoids calibration errors by summing 1 / (k + rank_i) across rankers with standard smoothing constant k = 60, rewarding candidates surfaced near the top of multiple retrieval channels.",
            ),
            (
                "Latency Budgeting for Dual-Stage Retrieval",
                "Executing FTS5 BM25 candidate retrieval and vectorized NumPy dot-product scoring in parallel keeps total retrieval latency below 15 ms for corpora under 100k chunks. Limiting candidate fan-out before fusion prevents tail latency bloat while preserving top-k recall.",
            ),
            (
                "Score Tie-Breaking & Diversity Filtering",
                "When multiple chunks from the same document share identical RRF ranks, breaking ties via normalized dense cosine similarity and capping per-document saturation ensures broader evidence coverage across multi-document technical queries.",
            ),
            (
                "Query Expansion Without Lexical Drift",
                "Expanding technical queries with canonical domain aliases such as cache/Valkey or SQL/PostgreSQL inside dense concept projections boosts recall while leaving exact BM25 token matching unaltered.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-03",
        doc_title="Grounded RAG Citation & Faithfulness Patterns",
        sections=(
            (
                "Chunk Boundaries & Overlap Ratios",
                "Splitting documents on arbitrary byte offsets severs equations and caveats from their antecedents. Section-aware chunking with 15 to 25 percent trailing-to-leading overlap preserves semantic continuity across boundaries so retrieval pulls complete claims rather than orphaned clauses.",
            ),
            (
                "Extractive Attribution with Stable Chunk IDs",
                "Every synthesized architectural recommendation should bind claims to deterministic chunk identifiers such as [DOC-01-C2]. Stable IDs allow downstream evaluators and human reviewers to inspect the exact verbatim excerpt without re-running retrieval.",
            ),
            (
                "Abstention & Confidence Thresholds",
                "When top fused retrieval scores fall below empirical relevance baselines, grounded agents must avoid speculative extrapolation. Explicit abstention or requesting narrower query constraints prevents plausible-sounding fabrication when corpus coverage is thin.",
            ),
            (
                "Context Window Packing & Citation Density",
                "Ordering retrieved excerpts with the highest-scoring evidence near the beginning and end of the prompt mitigates lost-in-the-middle degradation. Compact 250-to-400-token chunks balance citation granularity against prompt token efficiency.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-04",
        doc_title="LLM Agent Evaluation & Regression Harnesses",
        sections=(
            (
                "Trajectory Assertions Over Final-String Matching",
                "Evaluating stateful tool-calling agents strictly on final prose overlooks silent failures such as skipped SQL guards or stale memory reads. Golden test suites should assert ordered tool call trajectories, argument schema adherence, and side-effect invariants.",
            ),
            (
                "Schema Compliance & Repair Telemetry",
                "Tracking first-pass Pydantic validation failure rates alongside post-repair recovery rates reveals subtle prompt regressions early. If repair frequency exceeds 10 percent on a contract, tighten JSON schema field descriptions or simplify nested unions.",
            ),
            (
                "Multi-Turn Memory Consistency Checks",
                "Stateful agents must be evaluated across multi-turn sequences where constraints evolve—for example shrinking a monthly budget from $500 to $250. Regression assertions verify that superseded facts are marked inactive and never leak back into turn-two plans.",
            ),
            (
                "Deterministic Baseline Planners in CI",
                "Maintaining a zero-key deterministic planner path enables fast, reproducible pytest suites in continuous integration without external API flakiness, reserving live LLM verification for scheduled nightly canary runs.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-05",
        doc_title="PostgreSQL & SQLite Query Planning & Indexing",
        sections=(
            (
                "Composite B-Tree Index Column Ordering",
                "In composite B-Tree indexes, equality predicates should precede range predicates to maximize index selectivity. Ordering columns as (session_id, fact_key, status) enables single-probe lookups before scanning timestamp ranges.",
            ),
            (
                "SQLite WAL Mode & Serverless Persistence",
                "Enabling Write-Ahead Logging (PRAGMA journal_mode=WAL) allows concurrent readers alongside a single writer without reader-writer lock contention. On read-only serverless deployments, placing SQLite inside ephemeral /tmp guarantees writable multi-turn state during warm container reuse.",
            ),
            (
                "Covering Indexes & EXPLAIN QUERY PLAN",
                "Adding projected filter columns to a covering index lets the query engine satisfy lookups via index-only scans without fetching heap pages. Always inspect EXPLAIN QUERY PLAN to catch unintended full table scans before production traffic scales.",
            ),
            (
                "N+1 Query Elimination in API Handlers",
                "Fetching parent session rows followed by per-message SQL queries creates linear latency growth. Batch-loading messages and memory facts via indexed session_id predicates keeps endpoint latency flat regardless of turn count.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-06",
        doc_title="Circuit Breakers, Bulkheads & Adaptive Retries",
        sections=(
            (
                "Three-State Circuit Breaker Mechanics",
                "A circuit breaker transitions from CLOSED to OPEN when rolling error rates exceed a threshold such as 50 percent over 20 requests. After a cool-down interval, HALF-OPEN probes admit limited canary traffic before restoring normal throughput.",
            ),
            (
                "Exponential Backoff with Full Jitter",
                "Retrying transient 503 or timeout failures at fixed intervals creates synchronized retry storms. Full jitter sampling between 0 and min(cap, base * 2^attempt) spreads recovery load evenly across downstream instances.",
            ),
            (
                "Retry Amplification & Deadline Propagation",
                "Cascading retries across three microservice hops multiply load by 27x when each layer retries three times. Propagate upstream request deadlines so inner services abort work once the caller budget expires.",
            ),
            (
                "Thread-Pool & Semaphore Bulkheads",
                "Isolating slow external LLM providers behind dedicated bounded semaphores prevents slow sockets from exhausting shared web worker pools and starving fast health checks or SQL memory endpoints.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-07",
        doc_title="Distributed Rate Limiting Algorithms",
        sections=(
            (
                "Token Bucket vs Leaky Bucket Shaping",
                "Token bucket limiters permit controlled short bursts up to bucket capacity while enforcing long-term average refill rates. Leaky bucket queues smooth egress strictly at constant intervals, making token buckets preferable for interactive APIs.",
            ),
            (
                "Atomic Sliding Window Counter in Redis/Valkey",
                "A sliding window counter approximates exact sliding logs using two fixed buckets weighted by overlap percentage inside an atomic Lua script. This achieves O(1) memory per tenant key compared to O(N) sorted-set event logs.",
            ),
            (
                "Multi-Tenant Fairness & Priority Lanes",
                "Separating control-plane traffic from bulk batch ingestion across distinct quota keys ensures noisy batch jobs cannot exhaust interactive user rate limits during peak hours.",
            ),
            (
                "Graceful 429 Signaling & Retry-After Headers",
                "Rate limiters should emit deterministic Retry-After and X-RateLimit-Remaining headers so compliant SDKs pause cleanly rather than spinning tight retry loops against gateway edges.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-08",
        doc_title="FastAPI Async Concurrency & Event Loop Hygiene",
        sections=(
            (
                "Avoiding Blocking I/O on the Asyncio Loop",
                "Calling synchronous network libraries or heavy CPU compression directly inside async def routes stalls the single-threaded event loop for every concurrent request. Offload synchronous SQLite or compute calls or use bounded thread pools.",
            ),
            (
                "HTTPX Client Connection Pooling",
                "Instantiating a fresh httpx.AsyncClient per LLM turn incurs repeated TCP and TLS handshakes. Reusing pooled clients with explicit connect and read timeouts trims 40 to 120 ms per external tool cycle.",
            ),
            (
                "Bounded Concurrency with asyncio.Semaphore",
                "When fanning out parallel RAG lookups or LLM tool invocations, wrapping tasks in an asyncio.Semaphore protects downstream database pools and upstream API rate limits from burst exhaustion.",
            ),
            (
                "Graceful Shutdown & In-Flight Draining",
                "Uvicorn workers should cancel background tasks cleanly during SIGTERM and finish active SQL commits before terminating connections so session histories remain consistent.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-09",
        doc_title="Stateful Agent Memory & Conflict Resolution",
        sections=(
            (
                "Semantic Facts vs Episodic Conversation Logs",
                "Storing raw chat transcripts alone forces models to re-scan noisy history on every turn. Extracting structured semantic facts across categories like stack, budget, constraint, goal, and preference keeps prompt context compact and queryable.",
            ),
            (
                "Superseding Conflicting Constraints Safely",
                "Appending contradictory facts without invalidating older rows causes erratic recommendations. When a user updates budget or swaps cache technology, the memory engine must mark prior active facts for the same key as superseded while retaining audit history.",
            ),
            (
                "Turn-Scoped Confidence & Provenance",
                "Recording confidence scores and source_turn integers on every memory row lets engineers trace exactly which conversational turn introduced or overrode a constraint during debugging.",
            ),
            (
                "Deterministic Context Injection Budgets",
                "Prioritizing active constraints and budget rules before historical preferences guarantees critical system limits fit comfortably within strict model context budgets.",
            ),
            (
                "Auditable Memory Lifecycle & Deletion",
                "Allowing engineers to inspect superseded rows alongside active rows and delete erroneous entries ensures persistent SQL memory stays transparent and debuggable across long-lived sessions.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-10",
        doc_title="Structured Output Contracts & Repair Loops",
        sections=(
            (
                "Pydantic v2 Strict Contract Validation",
                "Using Pydantic v2 models with extra='forbid', bounded numeric ranges, and literal status enums transforms free-form agent synthesis into machine-consumable API payloads that downstream UI tables and workflows can trust.",
            ),
            (
                "Self-Healing Validation Error Feedback",
                "When an initial JSON draft violates field length minimums, score bounds, or missing array items, passing the exact Pydantic ValidationError paths into a targeted repair pass recovers valid output without discarding retrieved evidence.",
            ),
            (
                "Contract Selection by Task Shape",
                "ActionPlanContract fits phased rollout roadmaps with verification gates, ComparisonMatrixContract fits multi-vendor latency/cost tradeoffs, and TechnicalBriefContract fits audit findings with quantitative math checks.",
            ),
            (
                "Observing PASS vs REPAIRED Status States",
                "Exposing validation_attempts and repaired booleans directly in execution traces keeps runtime behavior transparent instead of hiding silent post-processing mutations from engineers.",
            ),
            (
                "Bounded Repair Convergence Guarantees",
                "Capping automatic schema repair attempts at one deterministic or guided retry prevents infinite validation loops while guaranteeing clear FAILED telemetry if structural corruption persists.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-11",
        doc_title="Safe SQL & Sandbox Execution Guardrails",
        sections=(
            (
                "Read-Only SQL Allowlisting & Keyword Guards",
                "Exposing raw SQL execution to LLM agents introduces catastrophic injection risks. Enforcing single-statement SELECT parsing, blocking DDL/DML/PRAGMA/ATTACH keywords, stripping comments, and verifying allowlisted table names stops destructive queries cold.",
            ),
            (
                "Preventing Cross-Table Exfiltration",
                "Even read-only SELECT queries must restrict FROM and JOIN targets to designated catalog tables. Blocking UNION and system catalog tables like sqlite_master prevents agents from reading internal memory or session tables through SQL.",
            ),
            (
                "AST-Based Arithmetic Sandboxing",
                "Never evaluate mathematical expressions from user or model output with Python eval(). Parsing expressions with ast.parse(mode='eval') and whitelisting binary numeric ops plus round, min, and max eliminates arbitrary code execution.",
            ),
            (
                "Bounded Resource Guards in Evaluators",
                "Safe evaluators must still cap exponent magnitudes and string sizes so expressions like 9**9999999 cannot trigger CPU or memory denial-of-service inside API workers.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-12",
        doc_title="Vector Quantization & HNSW Index Tuning",
        sections=(
            (
                "HNSW Graph Connectivity Parameters",
                "Hierarchical Navigable Small World (HNSW) graphs balance recall against RAM via M (edges per node) and efConstruction. Increasing efSearch at query time improves top-10 recall smoothly at the cost of linear distance evaluations.",
            ),
            (
                "Scalar Int8 vs Binary Quantization",
                "Compressing float32 vectors to scalar int8 cuts memory footprint by 4x while retaining roughly 98 percent recall after brief rescoring. Binary 1-bit quantization reduces RAM by 32x and works best paired with float32 re-ranking over top candidates.",
            ),
            (
                "Filtered Vector Search Challenges",
                "Applying selective metadata filters after top-k vector lookup starves result counts. Pre-filtering via bitmaps or iterative HNSW traversal preserves accuracy when filtering by category or monthly cost.",
            ),
            (
                "Memory Sizing Formula for Vector Nodes",
                "For 10 million 768-dimensional float32 vectors, raw embeddings consume roughly 30.7 GB before HNSW link overhead, making scalar quantization or disk-backed Qdrant/pgvector partitioning essential under tight monthly budgets.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-13",
        doc_title="Event-Driven Outbox Pattern & Idempotency",
        sections=(
            (
                "Transactional Outbox Atomicity",
                "Writing domain state changes and publishing an external message broker event in separate calls risks dual-write divergence. Persisting the event inside the same SQL transaction into an outbox table guarantees at-least-once delivery.",
            ),
            (
                "Idempotency Keys for Safe Retries",
                "Because outbox relays and network retries can deliver duplicate payloads, consumers should store processed idempotency keys with bounded TTLs and return cached success outcomes for repeated requests.",
            ),
            (
                "Dead-Letter Queues & Poison Pill Isolation",
                "Messages failing schema deserialization repeatedly block healthy queue partitions unless routed to an inspectable dead-letter queue after max delivery attempts.",
            ),
            (
                "Ordering Guarantees Within Partition Keys",
                "Partitioning Kafka or NATS streams by session_id preserves per-session causal order while letting independent sessions scale horizontally across consumer groups.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-14",
        doc_title="Observability: Traces, Metrics & Tail Latency",
        sections=(
            (
                "Instrumenting Every Tool Boundary",
                "Distributed agent runs span memory lookups, SQL inspections, math checks, and RAG searches. Capturing per-step duration_ms, status, and serialized I/O payloads pinpoints exactly which tool dominates end-to-end turn latency.",
            ),
            (
                "Tail Latency Amplification in Fan-Out Calls",
                "If an orchestrator invokes 5 parallel backend services each with 99th-percentile latency of 40 ms, the probability that at least one branch hits tail latency climbs sharply, raising overall p99 well above single-call SLA.",
            ),
            (
                "Coordinated Omission in Load Benchmarks",
                "Benchmarks that wait for each response before scheduling the next request under-report real queue wait times during stalls. Use open-loop Poisson arrival generators when measuring true p99 under target RPS.",
            ),
            (
                "Structured JSON Logs & Non-Color Signals",
                "Combining quantitative latency telemetry with explicit PASS, REPAIRED, and BLOCKED labels makes production audits deterministic for both automated alert rules and human operators.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-15",
        doc_title="Zero-Downtime Schema Migrations",
        sections=(
            (
                "Expand-and-Contract Migration Discipline",
                "Destructive column renames or drops break older application containers still draining traffic during rolling deploys. Expand-and-contract adds new nullable columns first, backfills in batches, deploys readers/writers, and removes legacy columns last.",
            ),
            (
                "Non-Blocking Concurrent Index Creation",
                "Standard CREATE INDEX acquires write locks across large PostgreSQL tables. Using CREATE INDEX CONCURRENTLY builds B-Tree structures without halting OLTP writes at the cost of two table scans.",
            ),
            (
                "Lock Timeouts on DDL Statements",
                "Even metadata-only ALTER TABLE commands queue behind long-running analytics queries and block subsequent writes. Always configure lock_timeout = '2s' inside migration scripts so stalled DDL aborts safely.",
            ),
            (
                "Dual-Write Verification Before Cutover",
                "Comparing row checksums between legacy and expanded columns during shadow-read phases builds quantitative confidence before retiring deprecated storage paths.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-16",
        doc_title="Edge & Serverless Cold-Start Optimization",
        sections=(
            (
                "Ephemeral Storage Lifecycle on Serverless Runtimes",
                "Serverless Python functions mount application code directories read-only. Databases initialized lazily into /tmp survive across warm invocations while cleanly re-seeding deterministically on fresh cold containers.",
            ),
            (
                "Trimming Dependency Footprint",
                "Heavy machine learning runtimes inflate serverless deployment archives and cold-start import latency by seconds. Using lightweight NumPy vector projections plus SQLite FTS5 delivers deterministic hybrid retrieval in milliseconds.",
            ),
            (
                "Lazy Initialization vs Startup Warmth",
                "Computing 80 chunk embeddings at process import adds negligible overhead (< 20 ms) when vectorized cleanly, whereas avoiding unneeded external network probes during startup ensures instant readiness probes.",
            ),
            (
                "Stateless Frontend + API Rewrite Routing",
                "Routing /api/* paths to serverless Python endpoints while serving prebuilt static Vite assets directly from edge CDN maximizes cache hit ratios and keeps UI navigation instantaneous.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-17",
        doc_title="Multi-Tenant Isolation & Cost Governance",
        sections=(
            (
                "Scoping Queries by Session and Tenant ID",
                "Every memory lookup and message persistence operation must enforce explicit WHERE session_id = ? filtering on indexed columns so conversational context never crosses isolation boundaries.",
            ),
            (
                "Infrastructure Budget Guardrails",
                "Selecting managed clusters without reviewing baseline monthly costs quickly breaks $250/month or $500/month targets. Inspecting catalog monthly_cost_usd alongside p99 latency enables disciplined cost-performance tradeoffs.",
            ),
            (
                "Tiered Model Routing & Prompt Caching",
                "Routing routine classification or repair checks to compact fast models while reserving frontier reasoning models for complex synthesis reduces per-turn LLM spend by 60 to 80 percent.",
            ),
            (
                "Token Budget Accounting per Session",
                "Tracking cumulative total_tokens per session flags runaway multi-turn loops early and signals when active SQL memory compression should replace raw transcript replay.",
            ),
        ),
    ),
    SourceDocument(
        doc_id="DOC-18",
        doc_title="High-Throughput Batch & Streaming Pipelines",
        sections=(
            (
                "Micro-Batching vs Per-Event Processing",
                "Flushing embeddings or database inserts row-by-row pays full transaction commit overhead on every record. Micro-batching 64 to 256 items amortizes disk fsync latency and lifts throughput by an order of magnitude.",
            ),
            (
                "Backpressure & Bounded Producer Queues",
                "Unbounded in-memory queues convert transient consumer slowdowns into out-of-memory crashes. Bounded asyncio.Queue capacities propagate backpressure cleanly upstream to ingestion gateways.",
            ),
            (
                "Watermarks & Late-Arriving Telemetry",
                "Streaming latency aggregators must define explicit allowed-lateness windows before finalizing p99 buckets so delayed mobile telemetry does not silently distort hourly SLA reports.",
            ),
            (
                "Deterministic Replayability from Immutable Logs",
                "Keeping ingestion offsets and pure transformation logic idempotent allows teams to reprocess historical corpora safely whenever chunk overlap sizes or embedding dimensions evolve.",
            ),
        ),
    ),
)


def build_overlapping_chunks() -> list[ChunkSeed]:
    """Generate ~78 overlapping chunks across all 18 source documents.

    Adjacent chunks within each document include explicit trailing-sentence overlap
    from the preceding section so context bridges naturally across chunk boundaries.
    """
    chunks: list[ChunkSeed] = []
    for doc in SOURCE_DOCUMENTS:
        prev_tail = ""
        for idx, (section, body) in enumerate(doc.sections, start=1):
            if prev_tail:
                combined = f"{prev_tail} {body}"
            else:
                combined = body

            # Extract final sentence as overlap seed for the next chunk
            sentences = [s.strip() for s in body.split(".") if s.strip()]
            prev_tail = f"{sentences[-1]}." if sentences else ""

            token_est = max(16, int(len(combined.split()) * 1.32))
            chunks.append(
                ChunkSeed(
                    chunk_id=f"{doc.doc_id}-C{idx}",
                    doc_id=doc.doc_id,
                    doc_title=doc.doc_title,
                    section=section,
                    chunk_index=idx,
                    token_estimate=token_est,
                    content=combined,
                )
            )
    return chunks


CATALOG_SEED_RECORDS: tuple[dict[str, object], ...] = (
    {
        "name": "Valkey 8.0 Cluster",
        "category": "cache",
        "language": "C",
        "license": "BSD-3-Clause",
        "p99_latency_ms": 1.4,
        "throughput_rps": 240000,
        "memory_mb": 2048,
        "monthly_cost_usd": 95,
        "ha_supported": 1,
        "summary": "Linux Foundation open-source in-memory key-value store with multi-threaded I/O and full Redis wire compatibility.",
        "recommended_use_case": "Sub-2ms semantic caching, singleflight locks, and distributed sliding-window rate limits under tight budgets.",
    },
    {
        "name": "Redis 7.4 Enterprise Node",
        "category": "cache",
        "language": "C",
        "license": "RSALv2",
        "p99_latency_ms": 1.6,
        "throughput_rps": 210000,
        "memory_mb": 2048,
        "monthly_cost_usd": 185,
        "ha_supported": 1,
        "summary": "Mature in-memory data structure store with Lua scripting, streams, and active-active replication options.",
        "recommended_use_case": "Low-latency read-through cache and pub/sub coordination where managed ecosystem tooling is prioritized.",
    },
    {
        "name": "Dragonfly In-Memory Store",
        "category": "cache",
        "language": "C++",
        "license": "BSL-1.1",
        "p99_latency_ms": 1.1,
        "throughput_rps": 420000,
        "memory_mb": 4096,
        "monthly_cost_usd": 160,
        "ha_supported": 1,
        "summary": "Shared-nothing multi-threaded cache engine designed for vertical core scaling and lock-free dash tables.",
        "recommended_use_case": "High-RPS hot-key caching on dense multi-core nodes without multi-shard proxy hops.",
    },
    {
        "name": "PostgreSQL 17 + pgvector",
        "category": "database",
        "language": "C",
        "license": "PostgreSQL",
        "p99_latency_ms": 14.5,
        "throughput_rps": 18500,
        "memory_mb": 4096,
        "monthly_cost_usd": 140,
        "ha_supported": 1,
        "summary": "ACID relational database with HNSW/IVFFlat vector indexes, GIN full-text tsvector, and transactional memory storage.",
        "recommended_use_case": "Unified hybrid RAG + relational SQL memory under $250/mo when operational simplicity matters.",
    },
    {
        "name": "SQLite 3.49 WAL + FTS5",
        "category": "database",
        "language": "C",
        "license": "Public-Domain",
        "p99_latency_ms": 2.2,
        "throughput_rps": 45000,
        "memory_mb": 256,
        "monthly_cost_usd": 15,
        "ha_supported": 0,
        "summary": "Embedded zero-network transactional engine with WAL concurrency and built-in BM25 FTS5 lexical ranking.",
        "recommended_use_case": "Single-node stateful runtimes, serverless /tmp agent stores, and sub-5ms local RAG indexing.",
    },
    {
        "name": "Qdrant 1.12 Vector Engine",
        "category": "vector_store",
        "language": "Rust",
        "license": "Apache-2.0",
        "p99_latency_ms": 6.8,
        "throughput_rps": 32000,
        "memory_mb": 8192,
        "monthly_cost_usd": 220,
        "ha_supported": 1,
        "summary": "Rust HNSW vector database with payload-filtered graph traversal, scalar int8 quantization, and sparse-dense hybrid support.",
        "recommended_use_case": "10M+ vector datasets requiring fast metadata-filtered p99 queries and quantization savings.",
    },
    {
        "name": "Milvus 2.5 Distributed",
        "category": "vector_store",
        "language": "Go",
        "license": "Apache-2.0",
        "p99_latency_ms": 11.2,
        "throughput_rps": 54000,
        "memory_mb": 16384,
        "monthly_cost_usd": 490,
        "ha_supported": 1,
        "summary": "Cloud-native disaggregated vector engine separating storage, query nodes, and GPU/CPU index builders.",
        "recommended_use_case": "Large multi-tenant clusters exceeding 50M vectors with dedicated ops budgets above $450/mo.",
    },
    {
        "name": "ClickHouse 24.8 Analytical",
        "category": "analytics",
        "language": "C++",
        "license": "Apache-2.0",
        "p99_latency_ms": 18.0,
        "throughput_rps": 65000,
        "memory_mb": 8192,
        "monthly_cost_usd": 240,
        "ha_supported": 1,
        "summary": "Columnar OLAP store with vectorized execution and high compression for trace spans and telemetry aggregations.",
        "recommended_use_case": "Real-time agent trace analytics, p99 SLA rollups, and token spend attribution.",
    },
    {
        "name": "DuckDB 1.1 Embedded OLAP",
        "category": "analytics",
        "language": "C++",
        "license": "MIT",
        "p99_latency_ms": 9.4,
        "throughput_rps": 14000,
        "memory_mb": 1024,
        "monthly_cost_usd": 35,
        "ha_supported": 0,
        "summary": "In-process columnar analytical SQL engine querying Parquet and Arrow directly with zero daemon overhead.",
        "recommended_use_case": "Offline RAG evaluation harnesses, batch regression scoring, and cost-efficient trace audits.",
    },
    {
        "name": "FastAPI + Uvicorn Async",
        "category": "runtime",
        "language": "Python",
        "license": "MIT",
        "p99_latency_ms": 8.5,
        "throughput_rps": 22000,
        "memory_mb": 512,
        "monthly_cost_usd": 45,
        "ha_supported": 1,
        "summary": "ASGI web runtime combining Pydantic v2 validation speed with asyncio concurrency and OpenAPI contracts.",
        "recommended_use_case": "Typed tool-calling orchestrators, schema-enforced REST gateways, and streaming backends.",
    },
    {
        "name": "Envoy Rate Limit Service",
        "category": "gateway",
        "language": "Go",
        "license": "Apache-2.0",
        "p99_latency_ms": 2.9,
        "throughput_rps": 95000,
        "memory_mb": 512,
        "monthly_cost_usd": 75,
        "ha_supported": 1,
        "summary": "Edge gRPC rate-limiting and circuit-breaking proxy backed by Redis/Valkey token counters.",
        "recommended_use_case": "Multi-tenant edge throttling, deadline propagation, and bulkhead isolation.",
    },
    {
        "name": "LiteLLM Proxy Gateway",
        "category": "gateway",
        "language": "Python",
        "license": "MIT",
        "p99_latency_ms": 16.0,
        "throughput_rps": 12000,
        "memory_mb": 1024,
        "monthly_cost_usd": 85,
        "ha_supported": 1,
        "summary": "Unified OpenAI-compatible routing gateway supporting provider fallbacks, budget tracking, and cache hooks.",
        "recommended_use_case": "Multi-provider LLM routing with per-key spend limits and automatic fallback retries.",
    },
    {
        "name": "Temporal Workflow Engine",
        "category": "runtime",
        "language": "Go",
        "license": "MIT",
        "p99_latency_ms": 19.5,
        "throughput_rps": 16000,
        "memory_mb": 4096,
        "monthly_cost_usd": 210,
        "ha_supported": 1,
        "summary": "Durable execution orchestrator persisting step state, exponential retry timers, and activity heartbeats.",
        "recommended_use_case": "Long-running multi-minute agent workflows needing crash recovery and deterministic replay.",
    },
    {
        "name": "NATS JetStream",
        "category": "messaging",
        "language": "Go",
        "license": "Apache-2.0",
        "p99_latency_ms": 2.6,
        "throughput_rps": 180000,
        "memory_mb": 1024,
        "monthly_cost_usd": 70,
        "ha_supported": 1,
        "summary": "Lightweight Raft-replicated messaging and KV store with consumer acknowledgments and tiny binary footprint.",
        "recommended_use_case": "Low-latency outbox event fan-out, worker queues, and micro-batch ingestion under $100/mo.",
    },
    {
        "name": "Apache Kafka 3.9 KRaft",
        "category": "messaging",
        "language": "Java",
        "license": "Apache-2.0",
        "p99_latency_ms": 7.8,
        "throughput_rps": 310000,
        "memory_mb": 8192,
        "monthly_cost_usd": 360,
        "ha_supported": 1,
        "summary": "High-throughput partitioned commit log with ZooKeeper-free KRaft metadata consensus and replayable retention.",
        "recommended_use_case": "Large-scale audit streaming, partitioned session logs, and multi-consumer event pipelines.",
    },
    {
        "name": "PgBouncer + Read Replica",
        "category": "database",
        "language": "C",
        "license": "ISC",
        "p99_latency_ms": 3.4,
        "throughput_rps": 60000,
        "memory_mb": 1024,
        "monthly_cost_usd": 120,
        "ha_supported": 1,
        "summary": "Transaction-level PostgreSQL connection pooler paired with read replica offload for high worker fan-out.",
        "recommended_use_case": "Preventing connection exhaustion when FastAPI async workers scale across serverless containers.",
    },
)
