from __future__ import annotations

import hashlib
import re
import numpy as np


EMBEDDING_DIM = 256
_TOKEN_RE = re.compile(r"[a-z0-9_]+")

# Concept clusters project semantically related engineering terms into shared
# subspace buckets so dense cosine similarity complements exact BM25 matches.
_CONCEPT_CLUSTERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("caching", ("cache", "caching", "redis", "valkey", "dragonfly", "ttl", "stampede", "singleflight", "xfetch", "eviction", "hot", "lfu", "lru")),
    ("hybrid_search", ("hybrid", "rrf", "reciprocal", "bm25", "fts5", "lexical", "dense", "cosine", "vector", "retrieval", "ranking", "embedding")),
    ("rag_grounding", ("rag", "grounding", "citation", "citations", "chunk", "chunking", "overlap", "faithfulness", "hallucination", "attribution", "excerpt")),
    ("sql_databases", ("sql", "sqlite", "postgres", "postgresql", "pgvector", "index", "btree", "wal", "explain", "query", "planner", "covering", "composite")),
    ("resilience", ("circuit", "breaker", "retry", "retries", "backoff", "jitter", "bulkhead", "timeout", "degradation", "resilience", "fallback", "half_open")),
    ("rate_limiting", ("rate", "limit", "limiter", "token", "bucket", "sliding", "window", "quota", "throttle", "burst", "lua")),
    ("concurrency", ("async", "asyncio", "fastapi", "uvicorn", "event", "loop", "threadpool", "semaphore", "pool", "backpressure", "concurrency", "throughput")),
    ("memory_state", ("memory", "fact", "facts", "supersede", "superseded", "conflict", "stateful", "session", "turn", "constraint", "budget", "preference")),
    ("schemas_eval", ("pydantic", "schema", "contract", "repair", "validation", "json", "eval", "evaluation", "regression", "trajectory", "strict")),
    ("security_guard", ("guard", "guardrail", "injection", "ast", "sandbox", "allowlist", "blocked", "readonly", "sanitize", "ddl", "dml", "pragma")),
    ("vector_indexes", ("hnsw", "quantization", "int8", "binary", "efsearch", "efconstruction", "qdrant", "milvus", "recall", "ann")),
    ("observability", ("latency", "p99", "p95", "p50", "trace", "tracing", "telemetry", "metrics", "span", "tail", "omission", "sla", "slo")),
    ("streaming_events", ("outbox", "idempotency", "kafka", "nats", "queue", "dlq", "streaming", "batch", "watermark", "deduplication")),
    ("serverless_cost", ("vercel", "serverless", "cold", "ephemeral", "tmp", "cost", "budget", "usd", "monthly", "tenant", "isolation")),
)


def _hash_bucket(key: str, seed: int = 0) -> tuple[int, float]:
    digest = hashlib.blake2b(f"{seed}:{key}".encode("utf-8"), digest_size=8).digest()
    raw = int.from_bytes(digest, "little")
    idx = raw % EMBEDDING_DIM
    sign = 1.0 if ((raw >> 16) & 1) == 0 else -1.0
    return idx, sign


def embed_text(text: str) -> np.ndarray:
    """Compute a deterministic 256-dim L2-normalized semantic projection vector."""
    vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        vec[0] = 1.0
        return vec

    # 1. Word unigrams
    for tok in tokens:
        idx, sign = _hash_bucket(tok, seed=11)
        vec[idx] += sign * 1.4

        # 2. Subword character 3/4-grams for morphological similarity
        if len(tok) >= 4:
            for n in (3, 4):
                for i in range(len(tok) - n + 1):
                    gram = tok[i : i + n]
                    g_idx, g_sign = _hash_bucket(gram, seed=29)
                    vec[g_idx] += g_sign * 0.35

    # 3. Word bigrams for phrase fidelity
    for i in range(len(tokens) - 1):
        bigram = f"{tokens[i]}_{tokens[i + 1]}"
        b_idx, b_sign = _hash_bucket(bigram, seed=47)
        vec[b_idx] += b_sign * 1.1

    # 4. Technical concept cluster amplification
    token_set = set(tokens)
    for concept_name, keywords in _CONCEPT_CLUSTERS:
        overlap = sum(1 for kw in keywords if kw in token_set)
        if overlap > 0:
            weight = min(3.5, 1.25 * (overlap ** 0.7))
            for sub in range(3):
                c_idx, c_sign = _hash_bucket(f"concept:{concept_name}:{sub}", seed=83)
                vec[c_idx] += c_sign * weight

    norm = float(np.linalg.norm(vec))
    if norm > 1e-12:
        vec /= norm
    else:
        vec[0] = 1.0
    return vec


def vector_to_blob(vec: np.ndarray) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def blob_to_vector(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)
