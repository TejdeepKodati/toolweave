import { BookOpenCheck, Braces, Database, SlidersHorizontal, Terminal } from "lucide-react";
import type { NavView } from "../types";

interface NavigationRailProps {
  activeView: NavView;
  onSelectView: (view: NavView) => void;
  onOpenRuntimeModal: () => void;
  isLiveMode: boolean;
}

const NAV_ITEMS: Array<{
  id: NavView;
  label: string;
  shortLabel: string;
  Icon: typeof Terminal;
}> = [
  { id: "studio", label: "Studio Workbench", shortLabel: "Studio", Icon: Terminal },
  { id: "memory", label: "SQL Memory Bank", shortLabel: "Memory", Icon: Database },
  { id: "rag", label: "RAG Knowledge Corpus", shortLabel: "Corpus", Icon: BookOpenCheck },
  { id: "schemas", label: "Pydantic Schema Contracts", shortLabel: "Schemas", Icon: Braces },
];

function BrandDraftingMark() {
  return (
    <svg
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className="text-[#D4A037]"
    >
      <path
        d="M4 7.5L12 3L20 7.5V16.5L12 21L4 16.5V7.5Z"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <path
        d="M8.5 9.5L15.5 14.5M15.5 9.5L8.5 14.5"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <circle cx="12" cy="12" r="1.75" fill="#E8EFEA" />
    </svg>
  );
}

export function NavigationRail({
  activeView,
  onSelectView,
  onOpenRuntimeModal,
  isLiveMode,
}: NavigationRailProps) {
  return (
    <>
      {/* Mobile (<768px) flow-positioned horizontal compact nav bar */}
      <header className="flex w-full shrink-0 items-center justify-between gap-1 border-b border-[#263832] bg-[#121C19] px-2 py-1.5 md:hidden">
        <div className="flex shrink-0 items-center gap-1.5">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded border border-[#263832] bg-[#0B1210]">
            <BrandDraftingMark />
          </div>
          <span className="font-display text-[13px] font-semibold tracking-tight text-[#E8EFEA]">
            ToolWeave
          </span>
        </div>

        <nav aria-label="Primary navigation" className="flex shrink-0 items-center gap-0.5">
          {NAV_ITEMS.map(({ id, shortLabel, label, Icon }) => {
            const active = activeView === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => onSelectView(id)}
                aria-label={label}
                aria-current={active ? "page" : undefined}
                className={`flex min-w-[42px] flex-col items-center justify-center gap-0.5 rounded px-1 py-1 text-[10px] font-medium transition-colors ${
                  active
                    ? "border border-[#D4A037]/50 bg-[#D4A037]/15 text-[#D4A037]"
                    : "border border-transparent text-[#93A89E] hover:bg-[#192622] hover:text-[#E8EFEA]"
                }`}
              >
                <Icon className="h-3.5 w-3.5" strokeWidth={1.85} aria-hidden="true" />
                <span>{shortLabel}</span>
              </button>
            );
          })}
          <button
            type="button"
            onClick={onOpenRuntimeModal}
            aria-label="Runtime and API Key Settings"
            className="relative flex min-w-[38px] flex-col items-center justify-center gap-0.5 rounded border border-transparent px-1 py-1 text-[10px] font-medium text-[#93A89E] transition-colors hover:bg-[#192622] hover:text-[#E8EFEA]"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" strokeWidth={1.85} aria-hidden="true" />
            <span>Keys</span>
            <span
              className={`absolute right-1 top-1 h-1.5 w-1.5 rounded-full ${
                isLiveMode ? "bg-[#34D399]" : "bg-[#D4A037]"
              }`}
              aria-hidden="true"
            />
          </button>
        </nav>
      </header>

      {/* Desktop (>=768px) 64px vertical icon rail */}
      <aside
        aria-label="Workspace rail"
        className="hidden w-16 shrink-0 flex-col items-center justify-between border-r border-[#263832] bg-[#121C19] py-3 md:flex"
      >
        <div className="flex flex-col items-center gap-4">
          <div
            title="ToolWeave Studio"
            className="flex h-10 w-10 items-center justify-center rounded-md border border-[#263832] bg-[#0B1210]"
          >
            <BrandDraftingMark />
          </div>

          <nav aria-label="Primary navigation" className="flex flex-col items-center gap-2">
            {NAV_ITEMS.map(({ id, label, shortLabel, Icon }) => {
              const active = activeView === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => onSelectView(id)}
                  title={label}
                  aria-label={label}
                  aria-current={active ? "page" : undefined}
                  className={`group relative flex h-11 w-11 flex-col items-center justify-center rounded-md border transition-colors ${
                    active
                      ? "border-[#D4A037]/60 bg-[#D4A037]/14 text-[#D4A037]"
                      : "border-transparent text-[#93A89E] hover:border-[#263832] hover:bg-[#192622] hover:text-[#E8EFEA]"
                  }`}
                >
                  <Icon className="h-[18px] w-[18px]" strokeWidth={1.85} aria-hidden="true" />
                  <span className="mt-0.5 text-[9px] font-medium tracking-tight">
                    {shortLabel}
                  </span>
                </button>
              );
            })}
          </nav>
        </div>

        <button
          type="button"
          onClick={onOpenRuntimeModal}
          title="Runtime & API Key Configuration"
          aria-label="Runtime and API Key Configuration"
          className="relative flex h-11 w-11 flex-col items-center justify-center rounded-md border border-[#263832] bg-[#192622]/70 text-[#93A89E] transition-colors hover:border-[#D4A037]/50 hover:text-[#E8EFEA]"
        >
          <SlidersHorizontal className="h-[18px] w-[18px]" strokeWidth={1.85} aria-hidden="true" />
          <span className="mt-0.5 text-[9px] font-medium">Runtime</span>
          <span
            className={`absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full ${
              isLiveMode ? "bg-[#34D399]" : "bg-[#D4A037]"
            }`}
            aria-hidden="true"
          />
        </button>
      </aside>
    </>
  );
}
