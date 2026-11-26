export type MemoryCategory = "preference" | "constraint" | "goal" | "stack" | "budget";
export type MemoryStatus = "active" | "superseded";
export type ToolStatus = "PASS" | "REPAIRED" | "BLOCKED" | "FAILED";
export type ContractName =
  | "ActionPlanContract"
  | "ComparisonMatrixContract"
  | "TechnicalBriefContract";

export type NavView = "studio" | "memory" | "rag" | "schemas";
export type InspectorTab = "trace" | "memory" | "citations" | "json";

export interface MemoryFactRecord {
  id: number;
  session_id: string;
  category: MemoryCategory;
  fact_key: string;
  fact_value: string;
  confidence: number;
  status: MemoryStatus;
  source_turn: number;
  updated_at: string;
}

export interface RagCitation {
  chunk_id: string;
  doc_id: string;
  doc_title: string;
  section: string;
  score: number;
  dense_score: number;
  bm25_score: number;
  excerpt: string;
}

export interface ToolTraceStep {
  step_index: number;
  tool_name: string;
  status: ToolStatus;
  duration_ms: number;
  input_payload: Record<string, unknown>;
  output_payload: Record<string, unknown>;
  summary: string;
}

export interface StructuredOutcomeRecord {
  contract_name: ContractName;
  schema_status: "PASS" | "REPAIRED" | "FAILED";
  validation_attempts: number;
  repaired: boolean;
  initial_errors: string[];
  payload: Record<string, unknown>;
}

export interface MessageRecord {
  id: number;
  session_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  trace: ToolTraceStep[];
  structured_output: StructuredOutcomeRecord | null;
  citations: RagCitation[];
  runtime_mode: string;
  latency_ms: number;
  created_at: string;
}

export interface SessionSummary {
  session_id: string;
  title: string;
  active_schema: ContractName;
  total_tokens: number;
  created_at: string;
  message_count: number;
  active_memory_count: number;
}

export interface SessionDetail {
  session: SessionSummary;
  messages: MessageRecord[];
  memory_facts: MemoryFactRecord[];
}

export interface AgentRunResponse {
  session: SessionSummary;
  user_message: MessageRecord;
  assistant_message: MessageRecord;
  memory_facts: MemoryFactRecord[];
}

export interface SchemaContractInfo {
  name: ContractName;
  description: string;
  required_fields: string[];
  json_schema: Record<string, unknown>;
}

export interface RagChunkSummary {
  chunk_id: string;
  doc_id: string;
  doc_title: string;
  section: string;
  chunk_index: number;
  token_estimate: number;
  content: string;
}

export interface RagDocumentGroup {
  doc_id: string;
  doc_title: string;
  chunk_count: number;
  chunks: RagChunkSummary[];
}

export interface RagCorpusResponse {
  total_documents: number;
  total_chunks: number;
  query: string | null;
  documents: RagDocumentGroup[];
  search_hits: RagCitation[];
}

export interface HealthResponse {
  status: "ok";
  runtime_mode: string;
  db_path: string;
  storage_ephemeral: boolean;
  corpus_documents: number;
  corpus_chunks: number;
  catalog_records: number;
  supported_contracts: ContractName[];
}

export interface LlmRuntimeConfig {
  mode: "local" | "byok";
  provider: "openai" | "gemini";
  apiKey: string;
  model: string;
  baseUrl: string;
}
