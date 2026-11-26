import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Cpu,
  Layers,
  Loader2,
  Plus,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import type {
  ContractName,
  MemoryFactRecord,
  MessageRecord,
  SessionSummary,
} from "../types";
import { MarkdownRichText } from "./MarkdownRichText";
import { StatusBadge } from "./StatusBadge";

interface ThreadPaneProps {
  sessions: SessionSummary[];
  activeSession: SessionSummary | null;
  messages: MessageRecord[];
  memoryFacts: MemoryFactRecord[];
  activeSchema: ContractName;
  runtimeLabel: string;
  isLiveMode: boolean;
  isRunning: boolean;
  focusedMessageId: number | null;
  errorMessage: string | null;
  onSelectSession: (sessionId: string) => void;
  onCreateSession: () => void;
  onChangeSchema: (schema: ContractName) => void;
  onOpenRuntimeModal: () => void;
  onFocusMessage: (msgId: number) => void;
  onSelectCitation: (msgId: number, chunkId: string) => void;
  onSendPrompt: (text: string, overrideSchema?: ContractName) => Promise<void>;
}

const STARTER_SCENARIOS: Array<{
  title: string;
  subtitle: string;
  schema: ContractName;
  prompt: string;
}> = [
  {
    title: "Stateful Cache & Budget Plan",
    subtitle: "Sets Python + Redis + $500/mo + p99 < 25ms in SQL memory",
    schema: "ActionPlanContract",
    prompt:
      "Design a low-latency semantic cache using Python and Redis with a $500/month budget and p99 < 25ms.",
  },
  {
    title: "Hybrid RRF & Vector Store Matrix",
    subtitle: "Compares pgvector vs Qdrant with 10M embedding scale",
    schema: "ComparisonMatrixContract",
    prompt:
      "Compare PostgreSQL pgvector vs Qdrant for 10M embeddings using hybrid RRF retrieval and fast p99 filtering.",
  },
  {
    title: "SQL Guard & Schema Repair Audit",
    subtitle: "Tests DROP TABLE blocking + Pydantic repair loop",
    schema: "TechnicalBriefContract",
    prompt:
      "Test SQL guard with: SELECT * FROM catalog_records; DROP TABLE memory_facts; and run schema repair check.",
  },
  {
    title: "Capacity Math & Async Pooling",
    subtitle: "AST arithmetic + FastAPI concurrency & PgBouncer check",
    schema: "ActionPlanContract",
    prompt:
      "Calculate throughput headroom for 250000 / (12 * 8) with 15% headroom and plan FastAPI async connection pooling.",
  },
];

export function ThreadPane({
  sessions,
  activeSession,
  messages,
  memoryFacts,
  activeSchema,
  runtimeLabel,
  isLiveMode,
  isRunning,
  focusedMessageId,
  errorMessage,
  onSelectSession,
  onCreateSession,
  onChangeSchema,
  onOpenRuntimeModal,
  onFocusMessage,
  onSelectCitation,
  onSendPrompt,
}: ThreadPaneProps) {
  const [input, setInput] = useState("");
  const [showStartersDrawer, setShowStartersDrawer] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, isRunning]);

  const activeFacts = memoryFacts.filter((f) => f.status === "active");
  const hasRedisOr500 = activeFacts.some(
    (f) =>
      (f.fact_key === "cache_backend" && f.fact_value.toLowerCase() === "redis") ||
      (f.fact_key === "monthly_budget_usd" && f.fact_value.includes("500"))
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isRunning) return;
    setInput("");
    setShowStartersDrawer(false);
    await onSendPrompt(trimmed);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void handleSubmit(e);
    }
  };

  return (
    <section
      aria-label="Agent Task and Conversation Thread"
      className="flex h-full min-h-0 min-w-0 flex-1 flex-col bg-[#0B1210]"
    >
      {/* Top Studio Control Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#263832] bg-[#121C19] px-3 py-2.5 md:px-4">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <select
            aria-label="Select session"
            value={activeSession?.session_id ?? ""}
            onChange={(e) => onSelectSession(e.target.value)}
            className="max-w-[200px] truncate rounded border border-[#263832] bg-[#0B1210] px-2.5 py-1.5 text-xs font-medium text-[#E8EFEA] sm:max-w-[240px]"
          >
            {sessions.map((s) => (
              <option key={s.session_id} value={s.session_id}>
                {s.title}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={onCreateSession}
            className="inline-flex items-center gap-1 rounded border border-[#263832] bg-[#192622] px-2.5 py-1.5 text-xs font-medium text-[#E8EFEA] transition-colors hover:border-[#D4A037]/60"
          >
            <Plus className="h-3.5 w-3.5 text-[#D4A037]" aria-hidden="true" />
            <span>New</span>
          </button>

          {messages.length > 0 && (
            <button
              type="button"
              onClick={() => setShowStartersDrawer((v) => !v)}
              className="inline-flex items-center gap-1 rounded border border-[#263832] bg-[#0B1210] px-2.5 py-1.5 text-xs text-[#93A89E] hover:border-[#354e45] hover:text-[#E8EFEA]"
            >
              <Sparkles className="h-3.5 w-3.5 text-[#D4A037]" aria-hidden="true" />
              <span>Scenarios</span>
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1.5 text-xs text-[#93A89E]">
            <Layers className="h-3.5 w-3.5 text-[#D4A037]" aria-hidden="true" />
            <span className="sr-only">Pydantic Output Contract</span>
            <select
              aria-label="Active Pydantic output contract"
              value={activeSchema}
              onChange={(e) => onChangeSchema(e.target.value as ContractName)}
              className="rounded border border-[#263832] bg-[#0B1210] px-2 py-1.5 font-mono text-[11px] text-[#E8EFEA]"
            >
              <option value="ActionPlanContract">ActionPlanContract</option>
              <option value="ComparisonMatrixContract">ComparisonMatrixContract</option>
              <option value="TechnicalBriefContract">TechnicalBriefContract</option>
            </select>
          </label>

          <button
            type="button"
            onClick={onOpenRuntimeModal}
            className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1.5 font-mono text-[11px] transition-colors ${
              isLiveMode
                ? "border-[#34D399]/40 bg-[#34D399]/10 text-[#34D399] hover:bg-[#34D399]/20"
                : "border-[#D4A037]/40 bg-[#D4A037]/10 text-[#D4A037] hover:bg-[#D4A037]/20"
            }`}
          >
            {isLiveMode ? (
              <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            ) : (
              <Cpu className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            )}
            <span className="max-w-[180px] truncate">{runtimeLabel}</span>
          </button>
        </div>
      </div>

      {/* Collapsible Scenario Drawer when thread already has turns */}
      {showStartersDrawer && messages.length > 0 && (
        <div className="border-b border-[#263832] bg-[#121C19]/90 px-3 py-2.5 md:px-4">
          <div className="mb-1.5 text-[11px] font-medium text-[#93A89E]">
            Launch curated diagnostic or multi-turn test prompt:
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {STARTER_SCENARIOS.map((sc) => (
              <button
                key={sc.title}
                type="button"
                disabled={isRunning}
                onClick={() => {
                  setShowStartersDrawer(false);
                  void onSendPrompt(sc.prompt, sc.schema);
                }}
                className="flex items-center justify-between gap-2 rounded border border-[#263832] bg-[#0B1210] px-2.5 py-2 text-left text-xs transition-colors hover:border-[#D4A037]/60"
              >
                <div className="min-w-0">
                  <div className="font-medium text-[#E8EFEA] truncate">{sc.title}</div>
                  <div className="font-mono text-[10px] text-[#93A89E] truncate">{sc.schema}</div>
                </div>
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[#D4A037]" aria-hidden="true" />
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Active Session Memory Strip */}
      {activeFacts.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 border-b border-[#263832] bg-[#121C19]/50 px-3 py-1.5 md:px-4">
          <span className="font-mono text-[10px] uppercase tracking-wider text-[#93A89E]">
            SQL Memory:
          </span>
          {activeFacts.slice(0, 6).map((fact) => (
            <span
              key={fact.id}
              className="inline-flex items-center gap-1 rounded border border-[#263832] bg-[#192622] px-2 py-0.5 font-mono text-[11px] text-[#E8EFEA]"
            >
              <span className="text-[#93A89E]">{fact.fact_key}=</span>
              <span className="text-[#D4A037]">{fact.fact_value}</span>
            </span>
          ))}
        </div>
      )}

      {/* Main Conversation Stream */}
      <div className="studio-hairline-grid flex-1 overflow-y-auto px-3 py-4 md:px-5">
        {messages.length === 0 ? (
          <div className="mx-auto max-w-2xl space-y-5 pt-2">
            <div className="space-y-1.5">
              <div className="font-mono text-[11px] uppercase tracking-widest text-[#D4A037]">
                Stateful Tool-Calling Workbench
              </div>
              <h1 className="font-display text-2xl font-semibold tracking-tight text-[#E8EFEA] sm:text-3xl">
                ToolWeave Execution Studio
              </h1>
              <p className="text-sm leading-relaxed text-[#93A89E]">
                Every turn executes deterministic or LLM-planned tools across persistent SQL memory, hybrid dense + FTS5 RAG citations, allowlisted catalog queries, AST math evaluation, and strict Pydantic v2 validation.
              </p>
            </div>

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              {STARTER_SCENARIOS.map((sc) => (
                <button
                  key={sc.title}
                  type="button"
                  disabled={isRunning}
                  onClick={() => void onSendPrompt(sc.prompt, sc.schema)}
                  className="group flex flex-col justify-between rounded-md border border-[#263832] bg-[#121C19] p-3.5 text-left transition-colors hover:border-[#D4A037]/60 hover:bg-[#192622]/70"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-display text-sm font-semibold text-[#E8EFEA] group-hover:text-[#D4A037]">
                        {sc.title}
                      </span>
                      <ArrowRight
                        className="h-3.5 w-3.5 shrink-0 text-[#93A89E] group-hover:text-[#D4A037]"
                        aria-hidden="true"
                      />
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-[#93A89E]">
                      {sc.subtitle}
                    </p>
                  </div>
                  <div className="mt-2.5 pt-2 border-t border-[#263832]/80 font-mono text-[10px] text-[#D4A037]">
                    {sc.schema}
                  </div>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto max-w-3xl space-y-4">
            {messages.map((msg) => {
              if (msg.role === "user") {
                return (
                  <div key={msg.id} className="flex justify-end">
                    <div className="max-w-[90%] rounded-md border border-[#263832] bg-[#192622] px-3.5 py-2.5 text-sm leading-relaxed text-[#E8EFEA] sm:max-w-[80%]">
                      {msg.content}
                    </div>
                  </div>
                );
              }

              const isFocused = focusedMessageId === msg.id;
              return (
                <article
                  key={msg.id}
                  onClick={() => onFocusMessage(msg.id)}
                  className={`rounded-md border bg-[#121C19] p-4 transition-colors ${
                    isFocused
                      ? "border-[#D4A037]/65"
                      : "border-[#263832] hover:border-[#354e45]"
                  }`}
                >
                  <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2 border-b border-[#263832] pb-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="rounded border border-[#263832] bg-[#0B1210] px-2 py-0.5 font-mono text-[10px] text-[#93A89E]">
                        {msg.runtime_mode}
                      </span>
                      {msg.structured_output && (
                        <StatusBadge status={msg.structured_output.schema_status} compact />
                      )}
                      {msg.trace.some((s) => s.status === "BLOCKED") && (
                        <StatusBadge status="BLOCKED" compact />
                      )}
                    </div>

                    <div className="flex items-center gap-2 font-mono text-[10px] text-[#93A89E]">
                      <span>{msg.trace.length} tools</span>
                      <span>{msg.latency_ms.toFixed(1)} ms</span>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onFocusMessage(msg.id);
                        }}
                        className={`rounded px-1.5 py-0.5 border ${
                          isFocused
                            ? "border-[#D4A037]/50 bg-[#D4A037]/15 text-[#D4A037]"
                            : "border-[#263832] bg-[#0B1210] text-[#93A89E] hover:text-[#E8EFEA]"
                        }`}
                      >
                        {isFocused ? "Inspecting" : "Inspect"}
                      </button>
                    </div>
                  </div>

                  <MarkdownRichText
                    content={msg.content}
                    onSelectCitation={(chunkId) => onSelectCitation(msg.id, chunkId)}
                  />
                </article>
              );
            })}

            {isRunning && (
              <div className="flex items-center gap-2 rounded-md border border-[#D4A037]/40 bg-[#121C19] px-4 py-3 text-xs text-[#E8EFEA]">
                <Loader2 className="h-4 w-4 animate-spin text-[#D4A037]" aria-hidden="true" />
                <span>Executing tool sequence, updating SQL memory &amp; verifying contract...</span>
              </div>
            )}

            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Error Banner */}
      {errorMessage && (
        <div
          role="alert"
          className="border-t border-[#F87171]/40 bg-[#F87171]/10 px-4 py-2 text-xs text-[#F87171]"
        >
          {errorMessage}
        </div>
      )}

      {/* Composer Bar */}
      <form
        onSubmit={handleSubmit}
        className="border-t border-[#263832] bg-[#121C19] px-3 py-2.5 md:px-4"
      >
        {hasRedisOr500 && (
          <div className="mb-2 flex flex-wrap items-center gap-1.5">
            <span className="font-mono text-[10px] text-[#93A89E]">Suggested Turn 2:</span>
            <button
              type="button"
              disabled={isRunning}
              onClick={() =>
                void onSendPrompt(
                  "Actually update our budget to $250/month and switch to Valkey. Keep p99 < 25ms and compare options.",
                  "ComparisonMatrixContract"
                )
              }
              className="rounded border border-[#D4A037]/40 bg-[#D4A037]/10 px-2 py-0.5 text-[11px] font-medium text-[#D4A037] hover:bg-[#D4A037]/20"
            >
              Update budget to $250/mo &amp; switch to Valkey (supersede SQL memory)
            </button>
          </div>
        )}

        <div className="flex items-end gap-2">
          <textarea
            aria-label="Prompt input"
            rows={2}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Describe an architecture task, update constraints, or probe SQL/math guards..."
            className="min-h-[44px] max-h-36 flex-1 resize-y rounded border border-[#263832] bg-[#0B1210] px-3 py-2 text-sm text-[#E8EFEA] placeholder:text-[#93A89E]/70"
          />
          <button
            type="submit"
            disabled={isRunning || !input.trim()}
            className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded bg-[#D4A037] px-3.5 text-xs font-semibold text-[#0B1210] transition-colors hover:bg-[#e1ae46] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Send className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
            <span>Run</span>
          </button>
        </div>
      </form>
    </section>
  );
}
