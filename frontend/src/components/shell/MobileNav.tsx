import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import Logo from "./Logo";
import { NavLinks, StatusPill, type Health } from "./Sidebar";

/** Below the desktop width: a top bar with a menu button that opens the same links in a drawer. */
export default function MobileNav({ health }: { health: Health }) {
  const [open, setOpen] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const { pathname } = useLocation();

  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    panel.current?.querySelector<HTMLElement>("button")?.focus();
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open]);

  const close = () => {
    setOpen(false);
    trigger.current?.focus();
  };

  // Escape closes; Tab stays inside the drawer while it is open.
  const keys = (e: KeyboardEvent) => {
    if (e.key === "Escape") return close();
    if (e.key !== "Tab" || !panel.current) return;
    const items = [...panel.current.querySelectorAll<HTMLElement>("a[href], button")];
    const edge = e.shiftKey ? items[0] : items[items.length - 1];
    if (document.activeElement === edge) {
      e.preventDefault();
      (e.shiftKey ? items[items.length - 1] : items[0]).focus();
    }
  };

  return (
    <>
      <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-white/[0.08] bg-void/70 px-4 py-3 backdrop-blur-xl lg:hidden">
        <button ref={trigger} type="button" onClick={() => setOpen(true)} aria-label="Open menu" aria-expanded={open} className="rounded-lg p-1.5 text-ink hover:bg-white/10">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
            <path d="M4 7h16M4 12h16M4 17h10" />
          </svg>
        </button>
        <Link to="/" className="flex items-center gap-2 font-extrabold tracking-tight text-white">
          <Logo size={26} />
          VERITAS
        </Link>
        <span className="ml-auto">
          <StatusPill health={health} />
        </span>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu" onKeyDown={keys}>
          <div className="animate-fade-in absolute inset-0 bg-black/70" onClick={close} aria-hidden />
          <div ref={panel} className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col border-r border-white/10 bg-surface p-4">
            <button type="button" onClick={close} className="mb-3 self-end rounded-lg px-3 py-1.5 text-sm text-slate-300 hover:bg-white/10">
              Close
            </button>
            <nav className="flex-1 overflow-y-auto" aria-label="Main navigation (menu)">
              <NavLinks onNavigate={close} />
            </nav>
          </div>
        </div>
      )}
    </>
  );
}
