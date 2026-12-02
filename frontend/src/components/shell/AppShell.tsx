import { useEffect, useRef, useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { RISK_STATEMENT } from "@/lib/statement";
import AmbientBackground from "../background/AmbientBackground";
import MobileNav from "./MobileNav";
import Sidebar, { type Health } from "./Sidebar";
import { PUBLIC_DEMO } from "@/lib/publicDemo";

const KEY = "veritas.sidebar";
const TITLES: Record<string, string> = {
  analyze: "Analyze filing",
  companies: "Company search",
  cases: "Investigations",
  evidence: "Evidence explorer",
  ask: "Ask the filing",
  compare: "Compare companies",
  models: "Model intelligence",
  system: "System status",
  about: "About",
};

// The user's choice is remembered; without one the sidebar starts collapsed on narrower laptop screens.
function startCollapsed(): boolean {
  try {
    const saved = window.localStorage.getItem(KEY);
    if (saved) return saved === "collapsed";
  } catch {
    /* storage can be blocked */
  }
  return window.innerWidth < 1280;
}

export default function AppShell({ health, children }: { health: Health; children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(startCollapsed);
  const { pathname } = useLocation();
  const section = pathname.split("/")[1] ?? "";
  const home = pathname === "/";
  const evidence = section === "evidence" || pathname.endsWith("/evidence");
  // a new page starts at the top; choosing another case on the same page does not jump
  const page = section === "cases" ? section : pathname;

  useEffect(() => {
    const title = evidence ? TITLES.evidence : pathname.endsWith("/ask") ? TITLES.ask : pathname === "/models/data" ? "Dataset and evaluation" : TITLES[section];
    document.title = title ? `${title} · VERITAS` : "VERITAS · Corporate financial intelligence";
    document.documentElement.scrollTop = 0;
  }, [section, page, evidence]);

  // after moving to another page, keyboard and screen-reader users continue from its content, not from the old link
  const shownPage = useRef(page);
  useEffect(() => {
    if (shownPage.current === page) return;
    shownPage.current = page;
    document.getElementById("content")?.focus({ preventScroll: true });
  }, [page]);

  const toggle = () => {
    setCollapsed(!collapsed);
    try {
      window.localStorage.setItem(KEY, collapsed ? "expanded" : "collapsed");
    } catch {
      /* storage can be blocked */
    }
  };

  return (
    <div className="min-h-screen text-ink">
      <AmbientBackground variant={home ? "hero" : "workspace"} />
      <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-brand-400 focus:px-4 focus:py-2">
        Skip to content
      </a>
      <Sidebar collapsed={collapsed} onToggle={toggle} health={health} />
      <div className={`relative z-10 transition-[padding] duration-300 ${collapsed ? "lg:pl-[4.5rem]" : "lg:pl-64"}`}>
        <MobileNav health={health} />
        {home ? (
          <main id="content" tabIndex={-1} className="focus:outline-none">
            {children}
          </main>
        ) : (
          <main key={section} id="content" tabIndex={-1} className={`mx-auto focus:outline-none space-y-8 px-5 py-10 md:px-8 md:py-12 ${evidence ? "max-w-[110rem]" : "max-w-6xl"}`}>
            {children}
            <footer className="space-y-1 border-t border-white/[0.08] pt-4 text-xs text-slate-400">
              <p className="text-slate-300">{RISK_STATEMENT}</p>
              <p>VERITAS research prototype. {PUBLIC_DEMO ? "This public demo saves no filings; bookmarks stay in your browser" : "Nothing is stored unless you save a case or bookmark a passage"}, and nothing is used for training.</p>
            </footer>
          </main>
        )}
      </div>
    </div>
  );
}
