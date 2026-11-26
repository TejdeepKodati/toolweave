import { useEffect, useState } from "react";
import { Braces, CheckCircle2 } from "lucide-react";
import { fetchSchemas } from "../api";
import type { ContractName, SchemaContractInfo } from "../types";

interface SchemaContractsViewProps {
  activeSchema: ContractName;
  onSelectActiveSchema: (schema: ContractName) => void;
}

export function SchemaContractsView({
  activeSchema,
  onSelectActiveSchema,
}: SchemaContractsViewProps) {
  const [contracts, setContracts] = useState<SchemaContractInfo[]>([]);
  const [selectedName, setSelectedName] = useState<ContractName>(activeSchema);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void fetchSchemas()
      .then((res) => setContracts(res))
      .finally(() => setLoading(false));
  }, []);

  const current = contracts.find((c) => c.name === selectedName) ?? contracts[0];

  return (
    <div className="flex-1 overflow-y-auto bg-[#0B1210] p-4 md:p-6">
      <div className="mx-auto max-w-5xl space-y-5">
        <div className="border-b border-[#263832] pb-4">
          <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-[#D4A037]">
            <Braces className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Pydantic v2 Output Contracts</span>
          </div>
          <h1 className="mt-1 font-display text-2xl font-semibold text-[#E8EFEA]">
            Strict Typed Contracts &amp; Repair Boundaries
          </h1>
          <p className="mt-1 text-xs text-[#93A89E]">
            Every agent turn passes through <code className="font-mono text-[#E8EFEA]">emit_structured_output</code> using <code className="font-mono text-[#E8EFEA]">extra=&apos;forbid&apos;</code>, range checks, and bounded automatic repair.
          </p>
        </div>

        {loading ? (
          <div className="rounded border border-[#263832] bg-[#121C19] p-6 text-xs text-[#93A89E]">
            Loading Pydantic v2 JSON schemas...
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="space-y-2.5 lg:col-span-5">
              {contracts.map((c) => {
                const isSelected = c.name === current?.name;
                const isDefaultActive = c.name === activeSchema;
                return (
                  <div
                    key={c.name}
                    className={`rounded-md border p-3.5 transition-colors ${
                      isSelected
                        ? "border-[#D4A037] bg-[#121C19]"
                        : "border-[#263832] bg-[#121C19]/70 hover:border-[#354e45]"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => setSelectedName(c.name)}
                      className="w-full text-left"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono text-sm font-semibold text-[#E8EFEA]">
                          {c.name}
                        </span>
                        {isDefaultActive && (
                          <span className="inline-flex items-center gap-1 rounded border border-[#34D399]/40 bg-[#34D399]/10 px-1.5 py-0.5 font-mono text-[10px] text-[#34D399]">
                            <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                            ACTIVE IN STUDIO
                          </span>
                        )}
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-[#93A89E]">
                        {c.description}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1">
                        {c.required_fields.map((rf) => (
                          <span
                            key={rf}
                            className="rounded border border-[#263832] bg-[#0B1210] px-1.5 py-0.5 font-mono text-[10px] text-[#D4A037]"
                          >
                            {rf}
                          </span>
                        ))}
                      </div>
                    </button>

                    {!isDefaultActive && (
                      <div className="mt-3 pt-2 border-t border-[#263832]">
                        <button
                          type="button"
                          onClick={() => onSelectActiveSchema(c.name)}
                          className="rounded border border-[#D4A037]/50 bg-[#D4A037]/10 px-2.5 py-1 font-mono text-[11px] text-[#D4A037] hover:bg-[#D4A037]/20"
                        >
                          Set Active in Studio
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="lg:col-span-7">
              {current && (
                <div className="rounded-md border border-[#263832] bg-[#121C19] p-3.5">
                  <div className="mb-2 flex items-center justify-between border-b border-[#263832] pb-2">
                    <span className="font-mono text-xs font-semibold text-[#D4A037]">
                      {current.name} — JSON Schema
                    </span>
                    <span className="font-mono text-[10px] text-[#93A89E]">
                      {current.required_fields.length} required fields
                    </span>
                  </div>
                  <pre className="max-h-[540px] overflow-auto rounded border border-[#263832] bg-[#0B1210] p-3 font-mono text-[11px] leading-relaxed text-[#E8EFEA] whitespace-pre-wrap break-words">
                    {JSON.stringify(current.json_schema, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
