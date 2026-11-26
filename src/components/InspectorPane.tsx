import { useEffect, useRef, useState } from "react";
import {
  Braces,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Database,
  FileSearch,
  Plus,
  Terminal,
  Trash2,
} from "lucide-react";
import type {
  InspectorTab,
  MemoryCategory,
  MemoryFactRecord,
  MessageRecord,
} from "../types";
import { StatusBadge } from "./StatusBadge";

interface InspectorPaneProps {
  activeTab: InspectorTab;
  onSelectTab: (tab: InspectorTab) => void;
  focusedMessage: MessageRecord | null;
  memoryFacts: MemoryFactRecord[];
  highlightedChunkId: string | null;
  onAddMemory: (payload: {
    category: MemoryCategory;
    fact_key: string;
    fact_value: string;
  }) => Promise<void>;
  onDeleteMemory: (factId: number) => Promise<void>;
}

const CATEGORIES: MemoryCategory[] = ["constraint", "budget", "stack", "goal", "preference"];

export function InspectorPane({
  activeTab,
  onSelectTab,
  focusedMessage,
  memoryFacts,
  highlightedChunkId,
  onAddMemory,
  onDeleteMemory,
}: InspectorPaneProps) {
  const [expandedSteps, setExpandedSteps] = useState<Record<number, boolean>>({ 1: true });
  const [copiedJson, setCopiedJson] = useState(false);
  const [showAddFact, setShowAddFact] = useState(false);
  const [factCategory, setFactCategory] = useState<MemoryCategory>("constraint");
  const [factKey, setFactKey] = useState("");
  const [factValue, setFactValue] = useState("");
  const [savingFact, setSavingFact] = useState(false);

  const chunkRefs = useRef<Record<string, HTMLDivElement | null>>({});

  useEffect(() => {
    if (highlightedChunkId && activeTab === "citations") {
      const target = chunkRefs.current[highlightedChunkId];
      if (target) {
        target.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    }
  }, [highlightedChunkId, activeTab]);

  useEffect(() => {
    // Expand any BLOCKED or REPAIRED step automatically, plus step 1
    if (!focusedMessage) return;
    const nextExpanded: Record<number, boolean> = {};
    focusedMessage.trace.forEach((step) => {
      if (
        step.step_index === 1 ||
        step.status === "BLOCKED" ||
        step.status === "REPAIRED" ||
        step.status === "FAILED"
      ) {
        nextExpanded[step.step_index] = true;
      }
    });
    setExpandedSteps(nextExpanded);
  }, [focusedMessage?.id]);

  const trace = focusedMessage?.trace ?? [];
  const citations = focusedMessage?.citations ?? [];
  const structured = focusedMessage?.structured_output ?? null;
  const activeFacts = memoryFacts.filter((f) => f.status === "active");
  const supersededFacts = memoryFacts.filter((f) => f.status === "superseded");

  const handleCopyJson = async () => {
    if (!structured) return;
    try {
      await navigator.clipboard.writeText(JSON.stringify(structured.payload, null, 2));
      setCopiedJson(true);
      window.setTimeout(() => setCopiedJson(false), 1800);
    } catch {
      // Clipboard fallback not critical
    }
  };

  const handleCreateFact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!factKey.trim() || !factValue.trim()) return;
    setSavingFact(true);
    try {
      await onAddMemory({
        category: factCategory,
        fact_key: factKey.trim(),
        fact_value: factValue.trim(),
      });
      setFactKey("");
      setFactValue("");
      setShowAddFact(false);
    } finally {
      setSavingFact(false);
    }
  };

  const tabs: Array<{
    id: InspectorTab;
    label: string;
    shortLabel: string;
    count: string | number;
    Icon: typeof Terminal;
  }> = [
    { id: "trace", label: "Tool Trace", shortLabel: "Trace", count: trace.length, Icon: Terminal },
    { id: "memory", label: "SQL Memory", shortLabel: "Memory", count: activeFacts.length, Icon: Database },
    { id: "citations", label: "RAG Citations", shortLabel: "Citations", count: citations.length, Icon: FileSearch },
    {
      id: "json",
      label: "Structured JSON",
      shortLabel: "JSON",
      count: structured ? structured.schema_status : "--",
      Icon: Braces,
    },
  ];

  return (
    <section
      aria-label="Execution Trace and Context Inspector"
      className="flex h-full min-h-0 w-full min-w-0 max-w-full flex-col overflow-hidden border-t border-[#263832] bg-[#121C19] studio:w-[440px] studio:shrink-0 studio:border-l studio:border-t-0"
    >
      {/* Inspector Tab Header */}
      <div
        role="tablist"
        aria-label="Inspector views"
        className="grid w-full max-w-full grid-cols-4 overflow-hidden border-b border-[#263832] bg-[#0B1210]/60"
      >
        {tabs.map(({ id, label, shortLabel, count, Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              role="tab"
              type="button"
              aria-label={label}
              aria-selected={active}
              onClick={() => onSelectTab(id)}
              className={`flex min-w-0 max-w-full flex-col items-center justify-center gap-0.5 overflow-hidden border-b-2 px-1 py-2 text-center transition-colors ${
                active
                  ? "border-[#D4A037] bg-[#121C19] text-[#E8EFEA]"
                  : "border-transparent text-[#93A89E] hover:bg-[#192622]/50 hover:text-[#E8EFEA]"
              }`}
            >
              <div className="flex items-center justify-center gap-1">
                <Icon
                  className={`h-3.5 w-3.5 shrink-0 ${active ? "text-[#D4A037]" : ""}`}
                  strokeWidth={1.85}
                  aria-hidden="true"
                />
                <span className="max-w-full truncate font-mono text-[10px] text-[#93A89E]">
                  {count}
                </span>
              </div>
              <span className="max-w-full truncate text-[11px] font-medium sm:hidden">
                {shortLabel}
              </span>
              <span className="hidden max-w-full truncate text-[11px] font-medium sm:inline">
                {label}
              </span>
            </button>
          );
        })}
      </div>

      {/* Inspector Body */}
      <div className="flex-1 overflow-y-auto p-3">
        {activeTab === "trace" && (
          <div className="space-y-2.5">
            {trace.length === 0 ? (
              <div className="rounded border border-[#263832] bg-[#192622]/60 p-4 text-xs text-[#93A89E]">
                Run a prompt in the Studio thread to inspect tool calls, SQL guard checks, AST math evaluations, and schema validation attempts.
              </div>
            ) : (
              trace.map((step) => {
                const isOpen = !!expandedSteps[step.step_index];
                return (
                  <div
                    key={step.step_index}
                    className="rounded border border-[#263832] bg-[#0B1210]/70"
                  >
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedSteps((prev) => ({
                          ...prev,
                          [step.step_index]: !prev[step.step_index],
                        }))
                      }
                      className="flex w-full items-start justify-between gap-2 px-3 py-2.5 text-left hover:bg-[#192622]/40"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {isOpen ? (
                            <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[#93A89E]" aria-hidden="true" />
                          ) : (
                            <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#93A89E]" aria-hidden="true" />
                          )}
                          <span className="font-mono text-[11px] text-[#93A89E]">
                            #{step.step_index}
                          </span>
                          <span className="font-mono text-xs font-medium text-[#D4A037] break-all">
                            {step.tool_name}
                          </span>
                          <StatusBadge status={step.status} compact />
                        </div>
                        <p className="mt-1 pl-5 text-xs leading-snug text-[#E8EFEA]/85 break-words">
                          {step.summary}
                        </p>
                      </div>
                      <span className="shrink-0 font-mono text-[10px] text-[#93A89E]">
                        {step.duration_ms.toFixed(1)} ms
                      </span>
                    </button>

                    {isOpen && (
                      <div className="space-y-2 border-t border-[#263832] bg-[#192622]/75 p-2.5">
                        <div>
                          <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-[#93A89E]">
                            Input Payload
                          </div>
                          <pre className="max-h-40 overflow-auto rounded border border-[#263832] bg-[#0B1210] p-2 font-mono text-[11px] leading-relaxed text-[#E8EFEA] whitespace-pre-wrap break-all">
                            {JSON.stringify(step.input_payload, null, 2)}
                          </pre>
                        </div>
                        <div>
                          <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-[#93A89E]">
                            Output Payload
                          </div>
                          <pre className="max-h-56 overflow-auto rounded border border-[#263832] bg-[#0B1210] p-2 font-mono text-[11px] leading-relaxed text-[#E8EFEA] whitespace-pre-wrap break-all">
                            {JSON.stringify(step.output_payload, null, 2)}
                          </pre>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        )}

        {activeTab === "memory" && (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="text-xs text-[#93A89E]">
                <span className="font-mono text-[#E8EFEA]">{activeFacts.length}</span> active /{" "}
                <span className="font-mono">{supersededFacts.length}</span> superseded
              </div>
              <button
                type="button"
                onClick={() => setShowAddFact((v) => !v)}
                className="inline-flex items-center gap-1 rounded border border-[#263832] bg-[#192622] px-2.5 py-1 text-xs font-medium text-[#E8EFEA] hover:border-[#D4A037]/60"
              >
                <Plus className="h-3.5 w-3.5 text-[#D4A037]" aria-hidden="true" />
                <span>Add / Override Fact</span>
              </button>
            </div>

            {showAddFact && (
              <form
                onSubmit={handleCreateFact}
                className="space-y-2 rounded border border-[#D4A037]/40 bg-[#192622] p-2.5 text-xs"
              >
                <div className="grid grid-cols-2 gap-2">
                  <select
                    aria-label="Fact category"
                    value={factCategory}
                    onChange={(e) => setFactCategory(e.target.value as MemoryCategory)}
                    className="rounded border border-[#263832] bg-[#0B1210] px-2 py-1.5 font-mono text-xs text-[#E8EFEA]"
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    placeholder="fact_key (e.g. monthly_budget_usd)"
                    value={factKey}
                    onChange={(e) => setFactKey(e.target.value)}
                    required
                    className="rounded border border-[#263832] bg-[#0B1210] px-2 py-1.5 font-mono text-xs text-[#E8EFEA]"
                  />
                </div>
                <input
                  type="text"
                  placeholder="fact_value (e.g. $250/month)"
                  value={factValue}
                  onChange={(e) => setFactValue(e.target.value)}
                  required
                  className="w-full rounded border border-[#263832] bg-[#0B1210] px-2 py-1.5 text-xs text-[#E8EFEA]"
                />
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setShowAddFact(false)}
                    className="rounded border border-[#263832] px-2.5 py-1 text-xs text-[#93A89E]"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={savingFact}
                    className="rounded bg-[#D4A037] px-2.5 py-1 text-xs font-semibold text-[#0B1210] disabled:opacity-50"
                  >
                    {savingFact ? "Saving..." : "Upsert Fact"}
                  </button>
                </div>
              </form>
            )}

            {memoryFacts.length === 0 ? (
              <div className="rounded border border-[#263832] bg-[#192622]/60 p-4 text-xs text-[#93A89E]">
                No persistent memory facts recorded in this session yet. Constraints, stack choices, and budgets extracted during turns appear here.
              </div>
            ) : (
              <div className="space-y-2">
                {memoryFacts.map((fact) => {
                  const isSuperseded = fact.status === "superseded";
                  return (
                    <div
                      key={fact.id}
                      className={`rounded border p-2.5 ${
                        isSuperseded
                          ? "border-[#263832]/70 bg-[#0B1210]/40 opacity-75"
                          : "border-[#263832] bg-[#192622]/80"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <StatusBadge
                              status={isSuperseded ? "SUPERSEDED" : "ACTIVE"}
                              compact
                            />
                            <span className="rounded border border-[#263832] bg-[#0B1210] px-1.5 py-0.5 font-mono text-[10px] text-[#93A89E]">
                              {fact.category}
                            </span>
                            <span className="font-mono text-[10px] text-[#93A89E]">
                              turn {fact.source_turn}
                            </span>
                          </div>
                          <div className="mt-1.5 font-mono text-xs text-[#D4A037] break-all">
                            {fact.fact_key}
                          </div>
                          <div
                            className={`mt-0.5 text-xs break-words ${
                              isSuperseded
                                ? "line-through text-[#93A89E]"
                                : "text-[#E8EFEA]"
                            }`}
                          >
                            {fact.fact_value}
                          </div>
                        </div>

                        <button
                          type="button"
                          onClick={() => onDeleteMemory(fact.id)}
                          aria-label={`Delete memory fact ${fact.fact_key}`}
                          className="rounded p-1 text-[#93A89E] hover:bg-[#0B1210] hover:text-[#F87171]"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {activeTab === "citations" && (
          <div className="space-y-2.5">
            {citations.length === 0 ? (
              <div className="rounded border border-[#263832] bg-[#192622]/60 p-4 text-xs text-[#93A89E]">
                No RAG chunk citations linked to the focused turn yet.
              </div>
            ) : (
              citations.map((cit) => {
                const isHighlighted = highlightedChunkId === cit.chunk_id;
                return (
                  <div
                    key={cit.chunk_id}
                    ref={(el) => {
                      chunkRefs.current[cit.chunk_id] = el;
                    }}
                    className={`rounded border p-3 transition-colors ${
                      isHighlighted
                        ? "border-[#D4A037] bg-[#D4A037]/10"
                        : "border-[#263832] bg-[#192622]/75"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="rounded border border-[#D4A037]/45 bg-[#0B1210] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[#D4A037]">
                        {cit.chunk_id}
                      </span>
                      <span className="font-mono text-[10px] text-[#93A89E]">
                        RRF {cit.score.toFixed(4)} | Dense {cit.dense_score.toFixed(3)} | BM25 {cit.bm25_score.toFixed(2)}
                      </span>
                    </div>
                    <div className="mt-1.5 font-display text-sm font-semibold text-[#E8EFEA]">
                      {cit.doc_title}
                    </div>
                    <div className="text-[11px] font-medium text-[#93A89E]">{cit.section}</div>
                    <p className="mt-2 rounded border border-[#263832] bg-[#0B1210] p-2.5 font-mono text-[11px] leading-relaxed text-[#E8EFEA]/90">
                      {cit.excerpt}
                    </p>
                  </div>
                );
              })
            )}
          </div>
        )}

        {activeTab === "json" && (
          <div className="space-y-3">
            {!structured ? (
              <div className="rounded border border-[#263832] bg-[#192622]/60 p-4 text-xs text-[#93A89E]">
                Validated Pydantic v2 contract JSON will appear here after running an agent turn.
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#263832] bg-[#192622] p-2.5">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-[#E8EFEA]">
                        {structured.contract_name}
                      </span>
                      <StatusBadge status={structured.schema_status} compact />
                    </div>
                    <div className="font-mono text-[11px] text-[#93A89E]">
                      attempts: {structured.validation_attempts} | repaired:{" "}
                      {structured.repaired ? "true" : "false"}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={handleCopyJson}
                    className="inline-flex items-center gap-1 rounded border border-[#263832] bg-[#0B1210] px-2.5 py-1 font-mono text-[11px] text-[#E8EFEA] hover:border-[#D4A037]/60"
                  >
                    {copiedJson ? (
                      <>
                        <Check className="h-3 w-3 text-[#34D399]" aria-hidden="true" />
                        <span>Copied</span>
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3 text-[#D4A037]" aria-hidden="true" />
                        <span>Copy JSON</span>
                      </>
                    )}
                  </button>
                </div>

                {structured.initial_errors.length > 0 && (
                  <div className="rounded border border-[#F59E0B]/40 bg-[#F59E0B]/10 p-2.5">
                    <div className="mb-1 font-mono text-[10px] uppercase tracking-wider text-[#F59E0B]">
                      Initial Validation Errors Repaired
                    </div>
                    <ul className="space-y-1 font-mono text-[11px] text-[#E8EFEA]/90">
                      {structured.initial_errors.map((err, i) => (
                        <li key={i} className="break-all">
                          - {err}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <pre className="overflow-x-auto rounded border border-[#263832] bg-[#0B1210] p-3 font-mono text-[11px] leading-relaxed text-[#E8EFEA] whitespace-pre-wrap break-words">
                  {JSON.stringify(structured.payload, null, 2)}
                </pre>
              </>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
