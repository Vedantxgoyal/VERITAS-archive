import { Link, useLocation } from "react-router-dom";
import Logo from "./Logo";
import { NAV } from "./nav";

export type Health = "checking" | "ok" | "down";

const STATUS: Record<Health, { label: string; dot: string }> = {
  ok: { label: "Models loaded", dot: "bg-emerald-400" },
  down: { label: "API unavailable", dot: "bg-red-400" },
  checking: { label: "Checking API", dot: "bg-slate-400" },
};

export function StatusPill({ health, compact = false }: { health: Health; compact?: boolean }) {
  const s = STATUS[health];
  return (
    <span className="inline-flex items-center gap-2 text-xs text-slate-300" data-testid="api-status" title={s.label}>
      <span className={`h-2 w-2 rounded-full ${s.dot}`} aria-hidden />
      <span className={compact ? "sr-only" : undefined}>{s.label}</span>
    </span>
  );
}

/** The grouped page links. Used by the desktop sidebar and the mobile menu. */
export function NavLinks({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const { pathname } = useLocation();
  // a company's evidence and question pages belong to those tools in the menu, not to company search
  const tool = ["/evidence", "/ask"].find((t) => pathname.startsWith(t) || pathname.endsWith(t));
  // pages below a link count as that page, except where another link is more specific
  const isCurrent = (to: string) =>
    tool ? to === tool : to === "/" || to === "/models" ? pathname === to : pathname === to || pathname.startsWith(`${to}/`);
  const row = `flex items-center gap-3 whitespace-nowrap rounded-lg py-2 text-[13px] font-medium transition ${collapsed ? "justify-center px-0" : "px-3"}`;
  return (
    <>
      {NAV.map((section) => (
        <div key={section.group} role="group" aria-label={section.group} className="mb-4">
          {collapsed ? (
            <div className="mx-3 mb-2 border-t border-white/10" aria-hidden />
          ) : (
            <p className="px-3 pb-1 text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-400">{section.group}</p>
          )}
          {section.items.map((item) =>
            item.to ? (
              <Link
                key={item.label}
                to={item.to}
                onClick={onNavigate}
                aria-label={item.label}
                title={collapsed ? item.label : undefined}
                aria-current={isCurrent(item.to) ? "page" : undefined}
                className={`${row} ${isCurrent(item.to) ? "bg-brand-500/20 text-white shadow-[inset_2px_0_0_#00d4ff]" : "text-slate-300 hover:bg-white/[0.07] hover:text-white"}`}
              >
                {item.icon}
                {!collapsed && <span>{item.label}</span>}
              </Link>
            ) : (
              <span
                key={item.label}
                aria-disabled="true"
                aria-label={`${item.label} (not implemented)`}
                title={`${item.label}: not implemented yet`}
                className={`${row} cursor-not-allowed text-slate-500`}
              >
                {item.icon}
                {!collapsed && (
                  <>
                    <span>{item.label}</span>
                    <span className="ml-auto rounded-full border border-white/10 px-1.5 text-[9px] font-semibold uppercase">Soon</span>
                  </>
                )}
              </span>
            ),
          )}
        </div>
      ))}
    </>
  );
}

export default function Sidebar({ collapsed, onToggle, health }: { collapsed: boolean; onToggle: () => void; health: Health }) {
  return (
    <aside
      className={`fixed inset-y-0 left-0 z-30 hidden flex-col border-r border-white/[0.08] bg-void/45 py-5 backdrop-blur-xl transition-[width] duration-300 lg:flex ${collapsed ? "w-[4.5rem]" : "w-64"}`}
      aria-label="Sidebar"
    >
      <div className={`flex items-center gap-3 ${collapsed ? "justify-center" : "px-5"}`}>
        <Logo />
        {!collapsed && (
          <div>
            <p className="text-lg font-extrabold leading-none tracking-tight text-white">VERITAS</p>
            <p className="mt-1 text-[11px] text-slate-300">Financial intelligence</p>
          </div>
        )}
      </div>
      <nav className="mt-6 flex-1 overflow-y-auto overflow-x-hidden px-3 [scrollbar-width:thin]" aria-label="Main navigation">
        <NavLinks collapsed={collapsed} />
      </nav>
      <div className={`flex items-center gap-2 pt-3 ${collapsed ? "flex-col" : "justify-between px-5"}`}>
        <StatusPill health={health} compact={collapsed} />
        <button
          type="button"
          onClick={onToggle}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed}
          className="rounded-lg p-1.5 text-slate-300 hover:bg-white/10 hover:text-white"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d={collapsed ? "M9 6l6 6-6 6" : "M15 6l-6 6 6 6"} />
          </svg>
        </button>
      </div>
    </aside>
  );
}
