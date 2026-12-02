import type { ReactNode } from "react";
import { PUBLIC_DEMO } from "@/lib/publicDemo";

const Icon = ({ children }: { children: ReactNode }) => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden className="shrink-0">
    {children}
  </svg>
);

export interface NavItem {
  label: string;
  /** No route means the page is not built yet: the entry is shown disabled. */
  to?: string;
  icon: ReactNode;
}

const ALL: { group: string; items: NavItem[] }[] = [
  {
    group: "Intelligence",
    items: [
      { label: "Overview", to: "/", icon: <Icon><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="3" /></Icon> },
      { label: "Company search", to: "/companies", icon: <Icon><path d="M4 21V5a2 2 0 012-2h8a2 2 0 012 2v16M16 9h2a2 2 0 012 2v10M3 21h18M8 7h4M8 11h4M8 15h4" /></Icon> },
      { label: "Investigations", to: "/cases", icon: <Icon><path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z" /></Icon> },
    ],
  },
  {
    group: "Analysis",
    items: [
      { label: "Analyze filing", to: "/analyze", icon: <Icon><path d="M4 19V9M10 19V5M16 19v-7M22 19H2" /></Icon> },
      { label: "Compare companies", to: "/compare", icon: <Icon><path d="M4 6h10M4 12h16M4 18h7" /></Icon> },
      { label: "Evidence explorer", to: "/evidence", icon: <Icon><circle cx="11" cy="11" r="7" /><path d="M20 20l-4-4M8 11h6" /></Icon> },
      { label: "Ask the filing", to: "/ask", icon: <Icon><path d="M21 12a8 8 0 01-8 8H4l2-3a8 8 0 1115-5z" /></Icon> },
    ],
  },
  {
    group: "Research",
    items: [
      { label: "Model intelligence", to: "/models", icon: <Icon><circle cx="12" cy="12" r="9" /><path d="M12 12V3M12 12l6 4M12 12L6 17" /></Icon> },
      { label: "Dataset & evaluation", to: "/models/data", icon: <Icon><ellipse cx="12" cy="6" rx="8" ry="3" /><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3" /></Icon> },
    ],
  },
  {
    group: "System",
    items: [
      { label: "System status", to: "/system", icon: <Icon><rect x="4" y="4" width="16" height="16" rx="3" /><path d="M9 9h6v6H9zM9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3" /></Icon> },
      { label: "About VERITAS", to: "/about", icon: <Icon><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></Icon> },
      { label: "Settings", icon: <Icon><path d="M4 8h10M18 8h2M4 16h2M10 16h10" /><circle cx="16" cy="8" r="2" /><circle cx="8" cy="16" r="2" /></Icon> },
    ],
  },
];

export const NAV = ALL.map((g) => ({ ...g, items: g.items.filter((i) => !(PUBLIC_DEMO && i.to === "/cases")) }));
