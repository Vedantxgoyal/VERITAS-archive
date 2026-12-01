import type { ReactNode } from "react";

const LEVEL: Record<string, string> = {
  Low: "bg-emerald-500/10 text-emerald-300 ring-emerald-500/30",
  Medium: "bg-amber-500/10 text-amber-300 ring-amber-500/30",
  High: "bg-red-500/10 text-red-300 ring-red-500/30",
};
const UNKNOWN = "bg-white/5 text-slate-300 ring-white/15";

export default function RiskBadge({ level, children, className = "px-2.5 py-0.5 text-xs", testId }: { level: string; children?: ReactNode; className?: string; testId?: string }) {
  return (
    <span data-testid={testId} className={`inline-block whitespace-nowrap rounded-full font-semibold ring-1 ${LEVEL[level] ?? UNKNOWN} ${className}`}>
      {children ?? level}
    </span>
  );
}
