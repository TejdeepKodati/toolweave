import { Activity, Database } from "lucide-react";

interface StatusBarProps {
  sessionId: string;
  activeMemoryCount: number;
  lastLatencyMs: number | null;
  healthy: boolean;
}

export function StatusBar({
  sessionId,
  activeMemoryCount,
  lastLatencyMs,
  healthy,
}: StatusBarProps) {
  return (
    <footer className="flex w-full shrink-0 flex-wrap items-center justify-between gap-x-3 gap-y-1 border-t border-[#263832] bg-[#121C19] px-3 py-1.5 font-mono text-[11px] text-[#93A89E] md:px-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 min-w-0">
        <span className="inline-flex items-center gap-1.5">
          <span
            className={`h-2 w-2 rounded-full ${
              healthy ? "bg-[#34D399]" : "bg-[#F59E0B]"
            }`}
            aria-hidden="true"
          />
          <span className="text-[#E8EFEA] truncate max-w-[140px] sm:max-w-none">
            {sessionId || "no-session"}
          </span>
        </span>
        <span className="inline-flex items-center gap-1 text-[#93A89E]">
          <Database className="h-3 w-3 text-[#D4A037]" strokeWidth={1.8} aria-hidden="true" />
          <span>{activeMemoryCount} active facts</span>
        </span>
        <span className="inline-flex items-center gap-1 text-[#93A89E]">
          <Activity className="h-3 w-3 text-[#34D399]" strokeWidth={1.8} aria-hidden="true" />
          <span>
            {lastLatencyMs !== null ? `${lastLatencyMs.toFixed(1)} ms` : "ready"}
          </span>
        </span>
      </div>

      <div className="ml-auto shrink-0 text-right">
        <a
          href="https://github.com/TejdeepKodati/toolweave"
          target="_blank"
          rel="noopener noreferrer"
          className="inline-block rounded px-1 py-0.5 font-mono text-[11px] text-[#93A89E] transition-colors hover:text-[#D4A037]"
        >
          {"made with \u2665 by Tejdeep"}
        </a>
      </div>
    </footer>
  );
}
