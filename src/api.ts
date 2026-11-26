import type {
  AgentRunResponse,
  ContractName,
  HealthResponse,
  LlmRuntimeConfig,
  MemoryCategory,
  MemoryFactRecord,
  RagCorpusResponse,
  SchemaContractInfo,
  SessionDetail,
  SessionSummary,
} from "./types";

async function parseJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) message = String(errBody.detail);
    } catch {
      // keep default HTTP status message
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return parseJson<HealthResponse>(await fetch("/api/health"));
}

export async function fetchSessions(): Promise<SessionSummary[]> {
  return parseJson<SessionSummary[]>(await fetch("/api/sessions"));
}

export async function createSession(
  title?: string,
  activeSchema: ContractName = "ActionPlanContract"
): Promise<SessionSummary> {
  return parseJson<SessionSummary>(
    await fetch("/api/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, active_schema: activeSchema }),
    })
  );
}

export async function fetchSessionDetail(sessionId: string): Promise<SessionDetail> {
  return parseJson<SessionDetail>(
    await fetch(`/api/sessions/${encodeURIComponent(sessionId)}`)
  );
}

export async function runAgentTurn(
  params: {
    sessionId?: string;
    message: string;
    activeSchema: ContractName;
  },
  runtimeConfig: LlmRuntimeConfig
): Promise<AgentRunResponse> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (runtimeConfig.mode === "byok" && runtimeConfig.apiKey.trim()) {
    headers["X-LLM-Api-Key"] = runtimeConfig.apiKey.trim();
    headers["X-LLM-Provider"] = runtimeConfig.provider;
    if (runtimeConfig.model.trim()) {
      headers["X-LLM-Model"] = runtimeConfig.model.trim();
    }
    if (runtimeConfig.baseUrl.trim()) {
      headers["X-LLM-Base-Url"] = runtimeConfig.baseUrl.trim();
    }
  }

  return parseJson<AgentRunResponse>(
    await fetch("/api/agent/run", {
      method: "POST",
      headers,
      body: JSON.stringify({
        session_id: params.sessionId,
        message: params.message,
        active_schema: params.activeSchema,
      }),
    })
  );
}

export async function upsertMemoryFact(
  sessionId: string,
  payload: {
    category: MemoryCategory;
    fact_key: string;
    fact_value: string;
    confidence?: number;
  }
): Promise<{ action: string; fact: MemoryFactRecord; superseded_ids: number[] }> {
  return parseJson(
    await fetch(`/api/memory/${encodeURIComponent(sessionId)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
  );
}

export async function deleteMemoryFact(sessionId: string, factId: number): Promise<void> {
  await parseJson(
    await fetch(`/api/memory/${encodeURIComponent(sessionId)}/${factId}`, {
      method: "DELETE",
    })
  );
}

export async function fetchRagCorpus(query?: string): Promise<RagCorpusResponse> {
  const suffix = query && query.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
  return parseJson<RagCorpusResponse>(await fetch(`/api/rag/documents${suffix}`));
}

export async function fetchSchemas(): Promise<SchemaContractInfo[]> {
  return parseJson<SchemaContractInfo[]>(await fetch("/api/schemas"));
}
