import { useEffect, useState } from "react";
import { Cpu, KeyRound, ShieldCheck, X } from "lucide-react";
import type { LlmRuntimeConfig } from "../types";

interface RuntimeModalProps {
  open: boolean;
  config: LlmRuntimeConfig;
  serverDefaultLabel: string;
  onSave: (next: LlmRuntimeConfig) => void;
  onClose: () => void;
}

export function RuntimeModal({
  open,
  config,
  serverDefaultLabel,
  onSave,
  onClose,
}: RuntimeModalProps) {
  const [draft, setDraft] = useState<LlmRuntimeConfig>(config);

  useEffect(() => {
    if (open) {
      setDraft(config);
    }
  }, [open, config]);

  if (!open) return null;

  const handleApply = (e: React.FormEvent) => {
    e.preventDefault();
    onSave(draft);
    onClose();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="runtime-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3 backdrop-blur-xs"
    >
      <div className="w-full max-w-lg rounded-lg border border-[#263832] bg-[#121C19] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#263832] px-4 py-3">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-[#D4A037]" strokeWidth={1.85} aria-hidden="true" />
            <h2
              id="runtime-modal-title"
              className="font-display text-base font-semibold text-[#E8EFEA]"
            >
              Runtime &amp; BYOK Provider Settings
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings modal"
            className="rounded p-1 text-[#93A89E] hover:bg-[#192622] hover:text-[#E8EFEA]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleApply} className="space-y-4 p-4 text-sm">
          <div className="rounded border border-[#263832] bg-[#192622] px-3 py-2 text-xs text-[#93A89E]">
            Server default runtime:{" "}
            <span className="font-mono text-[#E8EFEA]">{serverDefaultLabel}</span>
          </div>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => setDraft((d) => ({ ...d, mode: "local" }))}
              className={`flex items-start gap-2.5 rounded border p-3 text-left transition-colors ${
                draft.mode === "local"
                  ? "border-[#D4A037] bg-[#D4A037]/10 text-[#E8EFEA]"
                  : "border-[#263832] bg-[#0B1210] text-[#93A89E] hover:border-[#354e45]"
              }`}
            >
              <Cpu className="mt-0.5 h-4 w-4 shrink-0 text-[#D4A037]" aria-hidden="true" />
              <div>
                <div className="font-medium text-[#E8EFEA]">Local Deterministic Planner</div>
                <div className="mt-0.5 text-xs text-[#93A89E]">
                  Zero-key real Python tool pipeline, SQL memory, &amp; hybrid RAG.
                </div>
              </div>
            </button>

            <button
              type="button"
              onClick={() => setDraft((d) => ({ ...d, mode: "byok" }))}
              className={`flex items-start gap-2.5 rounded border p-3 text-left transition-colors ${
                draft.mode === "byok"
                  ? "border-[#34D399] bg-[#34D399]/10 text-[#E8EFEA]"
                  : "border-[#263832] bg-[#0B1210] text-[#93A89E] hover:border-[#354e45]"
              }`}
            >
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#34D399]" aria-hidden="true" />
              <div>
                <div className="font-medium text-[#E8EFEA]">Live LLM Provider (BYOK)</div>
                <div className="mt-0.5 text-xs text-[#93A89E]">
                  Session-only key sent via request header; never persisted in SQLite.
                </div>
              </div>
            </button>
          </div>

          {draft.mode === "byok" && (
            <div className="space-y-3 rounded border border-[#263832] bg-[#0B1210] p-3">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="block text-xs">
                  <span className="mb-1 block font-medium text-[#93A89E]">Provider</span>
                  <select
                    value={draft.provider}
                    onChange={(e) => {
                      const nextProv = e.target.value as "openai" | "gemini";
                      setDraft((d) => ({
                        ...d,
                        provider: nextProv,
                        model: nextProv === "gemini" ? "gemini-2.0-flash" : "gpt-4o-mini",
                        baseUrl:
                          nextProv === "gemini"
                            ? "https://generativelanguage.googleapis.com"
                            : "https://api.openai.com/v1",
                      }));
                    }}
                    className="w-full rounded border border-[#263832] bg-[#121C19] px-2.5 py-1.5 font-mono text-xs text-[#E8EFEA]"
                  >
                    <option value="openai">OpenAI-compatible</option>
                    <option value="gemini">Google Gemini</option>
                  </select>
                </label>

                <label className="block text-xs">
                  <span className="mb-1 block font-medium text-[#93A89E]">Model</span>
                  <input
                    type="text"
                    value={draft.model}
                    onChange={(e) => setDraft((d) => ({ ...d, model: e.target.value }))}
                    placeholder={draft.provider === "gemini" ? "gemini-2.0-flash" : "gpt-4o-mini"}
                    className="w-full rounded border border-[#263832] bg-[#121C19] px-2.5 py-1.5 font-mono text-xs text-[#E8EFEA]"
                  />
                </label>
              </div>

              <label className="block text-xs">
                <span className="mb-1 block font-medium text-[#93A89E]">API Key</span>
                <input
                  type="password"
                  value={draft.apiKey}
                  onChange={(e) => setDraft((d) => ({ ...d, apiKey: e.target.value }))}
                  placeholder={draft.provider === "gemini" ? "AIza..." : "sk-..."}
                  className="w-full rounded border border-[#263832] bg-[#121C19] px-2.5 py-1.5 font-mono text-xs text-[#E8EFEA]"
                />
              </label>

              <label className="block text-xs">
                <span className="mb-1 block font-medium text-[#93A89E]">Base URL</span>
                <input
                  type="text"
                  value={draft.baseUrl}
                  onChange={(e) => setDraft((d) => ({ ...d, baseUrl: e.target.value }))}
                  className="w-full rounded border border-[#263832] bg-[#121C19] px-2.5 py-1.5 font-mono text-xs text-[#E8EFEA]"
                />
              </label>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="rounded border border-[#263832] bg-[#192622] px-3 py-1.5 text-xs font-medium text-[#E8EFEA] hover:border-[#354e45]"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded bg-[#D4A037] px-3.5 py-1.5 text-xs font-semibold text-[#0B1210] transition-colors hover:bg-[#e1ae46]"
            >
              Apply Runtime
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
