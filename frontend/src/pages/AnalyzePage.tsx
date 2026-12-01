import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import FinancialForm from "@/components/FinancialForm";
import InvestigationPanel from "@/components/InvestigationPanel";
import Limitations from "@/components/Limitations";
import MdaInput from "@/components/MdaInput";
import PresetGallery from "@/components/PresetGallery";
import ResultsDashboard from "@/components/ResultsDashboard";
import Reveal from "@/components/Reveal";
import { buttonClass } from "@/components/ui/button";
import PageHeader from "@/components/ui/PageHeader";
import { ErrorState } from "@/components/ui/States";
import { hasProblems } from "@/lib/payload";
import { useAnalysis } from "@/state/analysis";

const STEPS = [
  ["1", "Pick a company", "Choose a real or fictional example, or type your own numbers and text."],
  ["2", "Analyze", "Three models score the filing: numbers, words, and both together."],
  ["3", "Read the result", "See the rank, the reasons behind it, and the limits."],
];

export default function AnalyzePage() {
  const a = useAnalysis();
  const navigate = useNavigate();
  const resultRef = useRef<HTMLDivElement>(null);
  const id = a.analysed?.id;
  const seen = useRef(id);

  // scroll to a result only when a new one arrives, not when coming back to the page
  useEffect(() => {
    if (id === seen.current) return;
    seen.current = id;
    resultRef.current?.scrollIntoView?.({ behavior: "smooth", block: "start" });
  }, [id]);

  return (
    <>
      <PageHeader eyebrow="Analyze filing" light="Which filings merit" strong="review?" subtitle="Rank a company's annual report with three models trained on past SEC cases. Pick an example, or enter your own numbers and text." />

      <div className="grid gap-3 md:grid-cols-3" role="group" aria-label="Steps">
        {STEPS.map(([n, title, text], i) => (
          <div key={n} style={{ animationDelay: `${120 + i * 90}ms` }} className="glass-tile animate-fade-up flex gap-3 p-4">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-500/25 text-sm font-semibold text-brand-200">{n}</span>
            <span>
              <span className="block text-sm font-semibold text-white">{title}</span>
              <span className="mt-0.5 block text-xs leading-relaxed text-slate-400">{text}</span>
            </span>
          </div>
        ))}
      </div>

      <PresetGallery companies={a.demos} activeId={a.active?.id ?? null} disabled={a.loading} disclaimer={a.disclaimer} realNote={a.realNote} onPick={a.pick} />

      <div className="grid gap-6 lg:grid-cols-12">
        <Reveal className="lg:col-span-7">
          <FinancialForm current={a.current} previous={a.previous} ratios={a.ratios} problems={a.problems} onChange={a.edit} disabled={a.loading} />
        </Reveal>
        <Reveal className="lg:col-span-5" delay={80}>
          <MdaInput value={a.mda} error={a.problems.mda} disabled={a.loading} onChange={a.setMda} />
        </Reveal>
      </div>

      <div className="flex flex-wrap items-center gap-4">
        <button type="button" onClick={() => void a.analyze()} disabled={a.loading} className={buttonClass("primary", "lg")}>
          Analyze filing
        </button>
        {a.status === "loading" && (
          <p role="status" className="flex items-center gap-3 text-sm text-slate-300">
            <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-300 border-t-transparent" aria-hidden />
            Analyzing financial and textual information...
          </p>
        )}
        {hasProblems(a.problems) && !a.loading && <p className="text-sm text-red-300">Please fix the highlighted inputs.</p>}
      </div>

      {a.error && <ErrorState message={a.error} />}

      <div ref={resultRef} className="scroll-mt-20">
        {a.result && a.status === "success" && <ResultsDashboard r={a.result} real={a.active?.real} company={a.active?.name.replace(" (synthetic)", "")} />}
        {a.result && a.status === "success" && a.analysed && (
          <div className="mt-6">
            <InvestigationPanel onOpenCase={(caseId) => navigate(`/cases/${caseId}`)} />
          </div>
        )}
      </div>
      <Reveal>
        <Limitations extra={a.result?.limitations.slice(1)} />
      </Reveal>
    </>
  );
}
