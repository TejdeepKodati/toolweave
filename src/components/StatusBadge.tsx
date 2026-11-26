import { CheckCircle2, RefreshCw, ShieldAlert, XCircle, CircleDot, Archive } from "lucide-react";

type BadgeVariant = "PASS" | "REPAIRED" | "BLOCKED" | "FAILED" | "ACTIVE" | "SUPERSEDED";

interface StatusBadgeProps {
  status: BadgeVariant;
  compact?: boolean;
}

const BADGE_STYLES: Record<
  BadgeVariant,
  {
    classes: string;
    label: string;
    Icon: typeof CheckCircle2;
  }
> = {
  PASS: {
    classes: "bg-[#34D399]/10 text-[#34D399] border-[#34D399]/35",
    label: "PASS",
    Icon: CheckCircle2,
  },
  REPAIRED: {
    classes: "bg-[#F59E0B]/10 text-[#F59E0B] border-[#F59E0B]/40",
    label: "REPAIRED",
    Icon: RefreshCw,
  },
  BLOCKED: {
    classes: "bg-[#F87171]/10 text-[#F87171] border-[#F87171]/40",
    label: "BLOCKED",
    Icon: ShieldAlert,
  },
  FAILED: {
    classes: "bg-[#F87171]/15 text-[#F87171] border-[#F87171]/45",
    label: "FAILED",
    Icon: XCircle,
  },
  ACTIVE: {
    classes: "bg-[#34D399]/10 text-[#34D399] border-[#34D399]/35",
    label: "ACTIVE",
    Icon: CircleDot,
  },
  SUPERSEDED: {
    classes: "bg-[#93A89E]/10 text-[#93A89E] border-[#263832]",
    label: "SUPERSEDED",
    Icon: Archive,
  },
};

export function StatusBadge({ status, compact = false }: StatusBadgeProps) {
  const cfg = BADGE_STYLES[status];
  const Icon = cfg.Icon;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border font-mono uppercase tracking-wider shrink-0 ${
        compact ? "px-1.5 py-0.5 text-[10px]" : "px-2 py-0.5 text-[11px]"
      } ${cfg.classes}`}
    >
      <Icon className="h-3 w-3 shrink-0" strokeWidth={2} aria-hidden="true" />
      <span>{cfg.label}</span>
    </span>
  );
}
