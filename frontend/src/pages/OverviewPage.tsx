import { Link } from "react-router-dom";
import OrbitalRings from "@/components/background/OrbitalRings";
import { buttonClass } from "@/components/ui/button";
import OverviewFigures from "@/features/overview/OverviewFigures";
import { RISK_STATEMENT } from "@/lib/statement";

/** The opening page: a full-screen introduction, then figures from the API. */
export default function OverviewPage() {
  return (
    <>
    <div className="flex min-h-[calc(100svh-3.5rem)] flex-col px-6 py-6 md:px-12 md:py-8 lg:min-h-screen">
      {/* the top bar already carries the name and menu on small screens */}
      <div className="hidden items-center justify-between gap-4 text-sm text-slate-200 lg:flex">
        <p className="tracking-[0.3em]">VERITAS</p>
        <Link to="/analyze" className="group flex items-center gap-3 hover:text-white">
          start review
          <span className="flex h-7 w-7 items-center justify-center rounded-full border border-white/40 transition group-hover:border-glow group-hover:text-glow" aria-hidden>
            →
          </span>
        </Link>
      </div>

      <div className="relative flex flex-1 flex-col items-center justify-center py-14 text-center">
        <OrbitalRings className="pointer-events-none absolute left-1/2 top-1/2 w-[min(54rem,100%)] -translate-x-1/2 -translate-y-1/2" />
        <div className="animate-fade-up relative">
          <h1 className="text-white">
            <span className="block text-[clamp(2.75rem,8vw,6rem)] font-light leading-[1.02] tracking-tight">Corporate</span>
            <span className="block text-[clamp(2.75rem,8.6vw,6.5rem)] font-extrabold leading-[1.02] tracking-tight">Intelligence</span>
          </h1>
          <p className="mt-4 text-base text-slate-200 md:text-lg">
            Investigate <strong className="font-bold uppercase tracking-wide text-brand-200">beyond the numbers</strong>
          </p>
          <p className="mx-auto mt-4 max-w-md text-sm leading-relaxed text-slate-300">
            Rank a filing from its financial figures and management discussion, then read what moved the score.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Link to="/analyze" className={buttonClass("primary", "lg")}>
              Analyze a filing
            </Link>
            <Link to="/companies" className={buttonClass("quiet", "lg")}>
              Explore companies
            </Link>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3 text-xs text-slate-300">
        <p className="max-w-xl leading-relaxed">{RISK_STATEMENT}</p>
        <a
          href="#figures"
          className="py-1 hover:text-white"
          onClick={(e) => {
            e.preventDefault();
            document.getElementById("figures")?.scrollIntoView?.({ behavior: "smooth" });
          }}
        >
          current figures ↓
        </a>
      </div>
    </div>
    <section id="figures" aria-label="Current figures" className="mx-auto max-w-6xl scroll-mt-16 space-y-4 px-5 py-12 md:px-8">
      <h2 className="text-3xl tracking-tight text-white">
        <span className="font-light">Current</span> <span className="font-extrabold">figures</span>
      </h2>
      <OverviewFigures />
      <p className="border-t border-white/[0.08] pt-4 text-xs text-slate-300">{RISK_STATEMENT}</p>
    </section>
    </>
  );
}
