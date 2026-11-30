import type { ReactNode } from "react";

export type View = "analyze" | "companies" | "cases" | "compare" | "evidence" | "system" | "about";

const Icon = ({ children }: { children: ReactNode }) => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    {children}
  </svg>
);

export const NAV: { id: View; label: string; hint: string; icon: ReactNode }[] = [
  { id: "analyze", label: "Analyze", hint: "Pick a company and score it", icon: <Icon><path d="M4 19V9M10 19V5M16 19v-7M22 19H2" /></Icon> },
  { id: "companies", label: "Companies", hint: "One company over the years", icon: <Icon><path d="M4 21V5a2 2 0 012-2h8a2 2 0 012 2v16M16 9h2a2 2 0 012 2v10M3 21h18M8 7h4M8 11h4M8 15h4" /></Icon> },
  { id: "cases", label: "Cases", hint: "Saved results and notes", icon: <Icon><path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z" /></Icon> },
  { id: "compare", label: "Compare", hint: "Rank all examples side by side", icon: <Icon><path d="M4 6h10M4 12h16M4 18h7" /></Icon> },
  { id: "evidence", label: "Evidence", hint: "Calibration and error analysis", icon: <Icon><circle cx="12" cy="12" r="9" /><path d="M12 12L12 3M12 12l6 4M12 12L6 17" /></Icon> },
  { id: "system", label: "System", hint: "What is running, live", icon: <Icon><rect x="4" y="4" width="16" height="16" rx="3" /><path d="M9 9h6v6H9zM9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3" /></Icon> },
  { id: "about", label: "About", hint: "How to read the results", icon: <Icon><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></Icon> },
];

export function Logo({ size = 34 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden>
      <defs>
        <linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#6366f1" />
          <stop offset="1" stopColor="#38bdf8" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill="url(#lg)" />
      <path d="M16 6l9 3.5v6.2c0 5.2-3.6 8.9-9 10.3-5.4-1.4-9-5.1-9-10.3V9.5L16 6z" fill="none" stroke="#fff" strokeWidth="1.8" strokeLinejoin="round" />
      <path d="M12 16l3 3 5-6" fill="none" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

interface Props {
  view: View;
  onChange: (v: View) => void;
  statusLabel: string;
  statusTone: "ok" | "down" | "checking";
}

const TONE = { ok: "bg-emerald-400", down: "bg-red-400", checking: "bg-slate-400" };

function StatusPill({ statusLabel, statusTone }: Pick<Props, "statusLabel" | "statusTone">) {
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs text-slate-200" data-testid="api-status">
      <span className={`h-2 w-2 rounded-full ${TONE[statusTone]} ${statusTone === "ok" ? "animate-glow" : ""}`} />
      {statusLabel}
    </span>
  );
}

/** Desktop: fixed left sidebar. Mobile: a compact top bar with the same buttons. */
export default function Sidebar({ view, onChange, statusLabel, statusTone }: Props) {
  return (
    <>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-white/10 bg-black/30 px-4 py-6 backdrop-blur-2xl lg:flex" aria-label="Main navigation">
        <div className="flex items-center gap-3 px-2">
          <Logo />
          <div>
            <p className="text-lg font-semibold leading-none tracking-tight text-white">VERITAS</p>
            <p className="mt-1 text-[11px] text-slate-400">Fraud Risk Intelligence</p>
          </div>
        </div>
        <nav className="mt-8 flex flex-1 flex-col gap-1">
          <p className="label-eyebrow px-3 pb-2">Menu</p>
          {NAV.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => onChange(n.id)}
              aria-current={view === n.id ? "page" : undefined}
              title={n.hint}
              className={`group flex items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm font-medium transition-all duration-300 ${
                view === n.id ? "bg-indigo-500/20 text-white ring-1 ring-indigo-400/40" : "text-slate-400 hover:bg-white/5 hover:text-white"
              }`}
            >
              <span className={`transition-transform duration-300 group-hover:scale-110 ${view === n.id ? "text-indigo-300" : ""}`}>{n.icon}</span>
              <span>
                {n.label}
                <span className="block text-[11px] font-normal text-slate-500">{n.hint}</span>
              </span>
            </button>
          ))}
        </nav>
        <div className="space-y-3 px-2">
          <StatusPill statusLabel={statusLabel} statusTone={statusTone} />
          <p className="rounded-xl border border-amber-400/20 bg-amber-400/5 p-3 text-[11px] leading-relaxed text-amber-200/90">
            Research prototype. A historical risk ranking, not a determination of fraud.
          </p>
        </div>
      </aside>

      <header className="sticky top-0 z-30 flex items-center gap-2 overflow-x-auto border-b border-white/10 bg-black/60 px-4 py-3 backdrop-blur-xl lg:hidden">
        <Logo size={28} />
        <nav className="flex flex-1 gap-1" aria-label="Main navigation (compact)">
          {NAV.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => onChange(n.id)}
              aria-current={view === n.id ? "page" : undefined}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${view === n.id ? "bg-indigo-500/25 text-white" : "text-slate-400"}`}
            >
              {n.label}
            </button>
          ))}
        </nav>
        <StatusPill statusLabel={statusLabel} statusTone={statusTone} />
      </header>
    </>
  );
}
