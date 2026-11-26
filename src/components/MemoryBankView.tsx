import { useState } from "react";
import { Database, Plus, Trash2 } from "lucide-react";
import type { MemoryCategory, MemoryFactRecord, SessionSummary } from "../types";
import { StatusBadge } from "./StatusBadge";

interface MemoryBankViewProps {
  activeSession: SessionSummary | null;
  sessions: SessionSummary[];
  memoryFacts: MemoryFactRecord[];
  onSelectSession: (sessionId: string) => void;
  onAddMemory: (payload: {
    category: MemoryCategory;
    fact_key: string;
    fact_value: string;
  }) => Promise<void>;
  onDeleteMemory: (factId: number) => Promise<void>;
}

const CATEGORIES: MemoryCategory[] = ["constraint", "budget", "stack", "goal", "preference"];

export function MemoryBankView({
  activeSession,
  sessions,
  memoryFacts,
  onSelectSession,
  onAddMemory,
  onDeleteMemory,
}: MemoryBankViewProps) {
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "superseded">("all");
  const [categoryFilter, setCategoryFilter] = useState<"all" | MemoryCategory>("all");
  const [category, setCategory] = useState<MemoryCategory>("budget");
  const [factKey, setFactKey] = useState("");
  const [factValue, setFactValue] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const filtered = memoryFacts.filter((f) => {
    if (statusFilter !== "all" && f.status !== statusFilter) return false;
    if (categoryFilter !== "all" && f.category !== categoryFilter) return false;
    return true;
  });

  const activeCount = memoryFacts.filter((f) => f.status === "active").length;
  const supersededCount = memoryFacts.filter((f) => f.status === "superseded").length;

  const handleUpsert = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!factKey.trim() || !factValue.trim()) return;
    setSubmitting(true);
    try {
      await onAddMemory({
        category,
        fact_key: factKey.trim(),
        fact_value: factValue.trim(),
      });
      setFactKey("");
      setFactValue("");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-w-0 flex-1 overflow-y-auto overflow-x-hidden bg-[#0B1210] p-4 md:p-6">
      <div className="mx-auto min-w-0 max-w-5xl space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#263832] pb-4">
          <div className="min-w-0 max-w-full">
            <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-[#D4A037]">
              <Database className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Persistent SQL Memory Bank</span>
            </div>
            <h1 className="mt-1 font-display text-2xl font-semibold text-[#E8EFEA]">
              Session Facts &amp; Conflict Superseding Audit
            </h1>
            <p className="mt-1 text-xs text-[#93A89E]">
              Updating an existing <code className="font-mono text-[#E8EFEA]">fact_key</code> automatically marks older active rows <code className="font-mono text-[#93A89E]">SUPERSEDED</code> while preserving history.
            </p>
          </div>

          <div className="flex min-w-0 w-full flex-wrap items-center gap-2 sm:w-auto">
            <select
              aria-label="Select session for memory bank"
              value={activeSession?.session_id ?? ""}
              onChange={(e) => onSelectSession(e.target.value)}
              className="min-w-0 w-full max-w-full truncate rounded border border-[#263832] bg-[#121C19] px-3 py-1.5 text-xs text-[#E8EFEA] sm:w-auto sm:max-w-[260px]"
            >
              {sessions.map((s) => (
                <option key={s.session_id} value={s.session_id}>
                  {s.title}
                </option>
              ))}
            </select>
            <div className="shrink-0 rounded border border-[#263832] bg-[#121C19] px-3 py-1.5 font-mono text-xs text-[#93A89E]">
              <span className="text-[#34D399]">{activeCount} active</span> /{" "}
              <span>{supersededCount} superseded</span>
            </div>
          </div>
        </div>

        {/* Upsert Form */}
        <form
          onSubmit={handleUpsert}
          className="grid grid-cols-1 gap-2.5 rounded-md border border-[#263832] bg-[#121C19] p-3.5 sm:grid-cols-12"
        >
          <select
            aria-label="Category"
            value={category}
            onChange={(e) => setCategory(e.target.value as MemoryCategory)}
            className="rounded border border-[#263832] bg-[#0B1210] px-2.5 py-2 font-mono text-xs text-[#E8EFEA] sm:col-span-2"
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
            className="rounded border border-[#263832] bg-[#0B1210] px-3 py-2 font-mono text-xs text-[#E8EFEA] sm:col-span-4"
          />
          <input
            type="text"
            placeholder="fact_value (e.g. $250/month)"
            value={factValue}
            onChange={(e) => setFactValue(e.target.value)}
            required
            className="rounded border border-[#263832] bg-[#0B1210] px-3 py-2 text-xs text-[#E8EFEA] sm:col-span-4"
          />
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center justify-center gap-1.5 rounded bg-[#D4A037] px-3 py-2 text-xs font-semibold text-[#0B1210] hover:bg-[#e1ae46] disabled:opacity-50 sm:col-span-2"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{submitting ? "Saving..." : "Upsert"}</span>
          </button>
        </form>

        {/* Filters */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            {(["all", "active", "superseded"] as const).map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`rounded border px-2.5 py-1 font-mono text-[11px] uppercase transition-colors ${
                  statusFilter === st
                    ? "border-[#D4A037] bg-[#D4A037]/15 text-[#D4A037]"
                    : "border-[#263832] bg-[#121C19] text-[#93A89E] hover:text-[#E8EFEA]"
                }`}
              >
                {st}
              </button>
            ))}
          </div>

          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value as "all" | MemoryCategory)}
            className="rounded border border-[#263832] bg-[#121C19] px-2.5 py-1 font-mono text-xs text-[#E8EFEA]"
          >
            <option value="all">all categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>

        {/* Memory Table */}
        {filtered.length === 0 ? (
          <div className="rounded-md border border-[#263832] bg-[#121C19] p-6 text-center text-xs text-[#93A89E]">
            No memory facts match the selected filter in this session.
          </div>
        ) : (
          <div className="overflow-x-auto rounded-md border border-[#263832] bg-[#121C19]">
            <table className="w-full min-w-[540px] text-left text-xs">
              <thead className="border-b border-[#263832] bg-[#192622] font-mono text-[11px] uppercase text-[#93A89E]">
                <tr>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Category</th>
                  <th className="px-3 py-2.5">Key</th>
                  <th className="px-3 py-2.5">Value</th>
                  <th className="px-3 py-2.5">Turn</th>
                  <th className="px-3 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#263832]">
                {filtered.map((fact) => {
                  const isSup = fact.status === "superseded";
                  return (
                    <tr key={fact.id} className={isSup ? "bg-[#0B1210]/40 opacity-75" : ""}>
                      <td className="px-3 py-2.5">
                        <StatusBadge status={isSup ? "SUPERSEDED" : "ACTIVE"} compact />
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[#93A89E]">{fact.category}</td>
                      <td className="px-3 py-2.5 font-mono text-[#D4A037]">{fact.fact_key}</td>
                      <td
                        className={`px-3 py-2.5 ${
                          isSup ? "line-through text-[#93A89E]" : "text-[#E8EFEA]"
                        }`}
                      >
                        {fact.fact_value}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[#93A89E]">
                        T{fact.source_turn}
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => void onDeleteMemory(fact.id)}
                          aria-label={`Delete fact ${fact.fact_key}`}
                          className="inline-flex rounded p-1 text-[#93A89E] hover:bg-[#192622] hover:text-[#F87171]"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
