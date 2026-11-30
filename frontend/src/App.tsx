import { useEffect, useRef, useState } from "react";
import { loadDemoCompanies, type DemoCompany } from "../demo";
import { fetchHealth, messageOf, predict } from "./api/client";
import About from "./components/About";
import CasesPage from "./components/CasesPage";
import CompanyProfiles from "./components/CompanyProfiles";
import EvidencePanel from "./components/EvidencePanel";
import CompareTable, { type CompareRow } from "./components/CompareTable";
import FinancialForm from "./components/FinancialForm";
import InvestigationPanel from "./components/InvestigationPanel";
import Limitations from "./components/Limitations";
import MdaInput from "./components/MdaInput";
import PresetGallery from "./components/PresetGallery";
import Reveal from "./components/Reveal";
import ResultsDashboard, { Card } from "./components/ResultsDashboard";
import Sidebar, { type View } from "./components/Sidebar";
import SystemPanel from "./components/SystemPanel";
import { buildRequest, hasProblems, toDraft, validate, type Draft, type Problems } from "./lib/payload";
import type { PredictRequest, PredictResponse, SavedCase } from "./lib/types";

type Status = "idle" | "loading" | "success" | "error";
type Health = "checking" | "ok" | "down";

const STEPS = [
  ["1", "Pick a company", "Choose a real or fictional example, or type your own numbers and text."],
  ["2", "Analyze", "Three models score the filing: numbers, words, and both together."],
  ["3", "Read the result", "See the risk score, the reasons behind it, and the limits."],
];

function Header({ eyebrow, title, subtitle }: { eyebrow: string; title: string; subtitle: string }) {
  return (
    <div className="animate-fade-up">
      <p className="label-eyebrow">{eyebrow}</p>
      <h1 className="heading-gradient mt-2 text-4xl font-semibold leading-tight tracking-tight md:text-5xl">{title}</h1>
      <p className="mt-3 max-w-2xl text-base leading-relaxed text-slate-400">{subtitle}</p>
    </div>
  );
}

export default function App() {
  const [view, setView] = useState<View>("analyze");
  const [current, setCurrent] = useState<Draft>({});
  const [previous, setPrevious] = useState<Draft>({});
  const [ratios, setRatios] = useState<Draft>({});
  const [mda, setMda] = useState("");
  const [problems, setProblems] = useState<Problems>({ fields: {} });
  const [status, setStatus] = useState<Status>("idle");
  const [result, setResult] = useState<PredictResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [analysed, setAnalysed] = useState<{ request: PredictRequest; id: number } | null>(null);
  const [health, setHealth] = useState<Health>("checking");
  const [demos, setDemos] = useState<DemoCompany[]>([]);
  const [disclaimer, setDisclaimer] = useState("");
  const [realNote, setRealNote] = useState<string | undefined>();
  const [active, setActive] = useState<DemoCompany | null>(null);
  const [rows, setRows] = useState<CompareRow[]>([]);
  const [comparing, setComparing] = useState<string | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetchHealth()
      .then((h) => setHealth(h.model_loaded ? "ok" : "down"))
      .catch(() => setHealth("down"));
    loadDemoCompanies()
      .then((d) => (setDemos(d.companies), setDisclaimer(d.disclaimer), setRealNote(d.realNote)))
      .catch(() => setHealth("down"));
  }, []);

  const loading = status === "loading" || comparing !== null;

  const edit = (scope: "current" | "previous" | "ratio", key: string, value: string) => {
    (scope === "current" ? setCurrent : scope === "previous" ? setPrevious : setRatios)((d) => ({ ...d, [key]: value }));
    setActive(null);
    setProblems((p) => ({ ...p, fields: Object.fromEntries(Object.entries(p.fields).filter(([k]) => k !== `${scope}.${key}`)) }));
  };

  const analyze = async (cur: Draft, prev: Draft, text: string, rat: Draft) => {
    if (loading) return;
    const found = validate(cur, prev, text, rat);
    setProblems(found);
    if (hasProblems(found)) {
      setStatus("idle");
      setError(null);
      return;
    }
    setStatus("loading");
    setError(null);
    try {
      const request = buildRequest(cur, prev, text, rat);
      setResult(await predict(request));
      setAnalysed((last) => ({ request, id: (last?.id ?? 0) + 1 }));
      setStatus("success");
      setTimeout(() => resultRef.current?.scrollIntoView?.({ behavior: "smooth", block: "start" }), 80);
    } catch (e) {
      setResult(null);
      setError(messageOf(e));
      setStatus("error");
    }
  };

  const pick = (c: DemoCompany) => {
    setView("analyze");
    setCurrent(c.current);
    setPrevious(c.previous);
    setRatios(c.ratios);
    setMda(c.mdaText);
    setActive(c);
    void analyze(c.current, c.previous, c.mdaText, c.ratios);
  };

  const openCase = (saved: SavedCase) => {
    const { request } = saved;
    const cur = toDraft(request.financial_features);
    const prev = toDraft(request.previous_year_features);
    const rat = toDraft(request.supplied_ratios);
    setView("analyze");
    setCurrent(cur);
    setPrevious(prev);
    setRatios(rat);
    setMda(request.mda_text);
    setActive((saved.snapshot.matched_example && demos.find((d) => d.name === saved.company)) || null);
    void analyze(cur, prev, request.mda_text, rat);
  };

  const compareAll = async () => {
    if (loading || demos.length === 0) return;
    setError(null);
    setRows([]);
    const out: CompareRow[] = [];
    try {
      for (const [i, c] of demos.entries()) {
        setComparing(`Analyzing ${i + 1} of ${demos.length}...`);
        out.push({ id: c.id, name: c.name, real: c.real, result: await predict(buildRequest(c.current, c.previous, c.mdaText, c.ratios)) });
      }
      setRows(out);
    } catch (e) {
      setError(messageOf(e));
      setStatus("error");
    } finally {
      setComparing(null);
    }
  };

  const tone = health === "ok" ? "ok" : health === "down" ? "down" : "checking";
  const label = health === "ok" ? "Models loaded" : health === "down" ? "API unavailable" : "Checking API";

  return (
    <div className="bg-aurora min-h-screen text-slate-100">
      <Sidebar view={view} onChange={setView} statusLabel={label} statusTone={tone} />

      <div className="lg:pl-64">
        <main key={view} className="mx-auto max-w-6xl space-y-8 px-5 py-10 md:px-8 md:py-14">
          {view === "analyze" && (
            <>
              <Header eyebrow="VERITAS" title="Does this filing look risky, historically?" subtitle="Rank a company's annual report with three models trained on past SEC cases. Pick an example, or enter your own numbers and text." />

              <div className="grid gap-3 md:grid-cols-3" role="group" aria-label="Steps">
                {STEPS.map(([n, title, text], i) => (
                  <div key={n} style={{ animationDelay: `${120 + i * 90}ms` }} className="glass-tile animate-fade-up flex gap-3 p-4">
                    <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-indigo-500/25 text-sm font-semibold text-indigo-200">{n}</span>
                    <span>
                      <span className="block text-sm font-semibold text-white">{title}</span>
                      <span className="mt-0.5 block text-xs leading-relaxed text-slate-400">{text}</span>
                    </span>
                  </div>
                ))}
              </div>

              <PresetGallery companies={demos} activeId={active?.id ?? null} disabled={loading} disclaimer={disclaimer} realNote={realNote} onPick={pick} />

              <div className="grid gap-6 lg:grid-cols-12">
                <Reveal className="lg:col-span-7">
                  <FinancialForm current={current} previous={previous} ratios={ratios} problems={problems} onChange={edit} disabled={loading} />
                </Reveal>
                <Reveal className="lg:col-span-5" delay={80}>
                  <MdaInput
                    value={mda}
                    error={problems.mda}
                    disabled={loading}
                    onChange={(v) => {
                      setMda(v);
                      setActive(null);
                      if (problems.mda) setProblems((p) => ({ ...p, mda: undefined }));
                    }}
                  />
                </Reveal>
              </div>

              <div className="flex flex-wrap items-center gap-4">
                <button
                  type="button"
                  onClick={() => void analyze(current, previous, mda, ratios)}
                  disabled={loading}
                  className="rounded-2xl bg-gradient-to-b from-indigo-400 to-indigo-600 px-9 py-4 text-base font-semibold tracking-wide text-white shadow-lg shadow-indigo-900/50 transition duration-300 hover:-translate-y-0.5 hover:shadow-xl hover:shadow-indigo-800/50 active:translate-y-0 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  ANALYZE FRAUD RISK
                </button>
                {status === "loading" && (
                  <p role="status" className="flex items-center gap-3 text-sm text-slate-300">
                    <span className="h-4 w-4 animate-spin rounded-full border-2 border-indigo-300 border-t-transparent" aria-hidden />
                    Analyzing financial and textual information...
                  </p>
                )}
                {hasProblems(problems) && !loading && <p className="text-sm text-red-300">Please fix the highlighted inputs.</p>}
              </div>

              {error && (
                <div role="alert" className="animate-fade-in rounded-2xl border border-red-400/40 bg-red-500/10 p-4 text-sm text-red-200">
                  {error}
                </div>
              )}

              <div ref={resultRef} className="scroll-mt-6">
                {result && status === "success" && <ResultsDashboard r={result} real={active?.real} company={active?.name.replace(" (synthetic)", "")} />}
                {result && status === "success" && analysed && (
                  <div className="mt-6">
                    <InvestigationPanel key={analysed.id} request={analysed.request} name={active?.name} onOpenCases={() => setView("cases")} />
                  </div>
                )}
              </div>
              <Reveal>
                <Limitations extra={result?.limitations.slice(1)} />
              </Reveal>
            </>
          )}

          {view === "companies" && (
            <>
              <Header eyebrow="Companies" title="A company over the years." subtitle="Reported figures for the real example companies, with a score only for years where showing one is honest." />
              <CompanyProfiles />
            </>
          )}

          {view === "cases" && (
            <>
              <Header eyebrow="Cases" title="Your saved investigations." subtitle="Keep a result with a status and notes, close it, and come back to it later. Saved on this computer only." />
              <CasesPage onOpen={openCase} />
            </>
          )}

          {view === "compare" && (
            <>
              <Header eyebrow="Compare" title="All examples, ranked." subtitle="Run every company through the real models and see them side by side, highest risk score first." />
              <div className="flex flex-wrap items-center gap-4">
                <button
                  type="button"
                  onClick={() => void compareAll()}
                  disabled={loading || demos.length === 0}
                  className="rounded-2xl bg-gradient-to-b from-indigo-400 to-indigo-600 px-7 py-3.5 text-sm font-semibold text-white shadow-lg shadow-indigo-900/50 transition duration-300 hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {comparing ?? `Run comparison on all ${demos.length}`}
                </button>
                {comparing && <span className="h-4 w-4 animate-spin rounded-full border-2 border-indigo-300 border-t-transparent" aria-hidden />}
              </div>
              {error && (
                <div role="alert" className="rounded-2xl border border-red-400/40 bg-red-500/10 p-4 text-sm text-red-200">
                  {error}
                </div>
              )}
              {rows.length > 0 ? (
                <CompareTable rows={rows} onSelect={(id) => { const c = demos.find((d) => d.id === id); if (c) pick(c); }} />
              ) : (
                !comparing && (
                  <Card title="Nothing to show yet" subtitle="Press the button above. Each company takes a fraction of a second.">
                    <p className="text-sm text-slate-400">Real companies and fictional examples are scored in one go.</p>
                  </Card>
                )
              )}
            </>
          )}

          {view === "evidence" && (
            <>
              <Header eyebrow="Evidence" title="How well does it really work?" subtitle="Calibration and error analysis of the three models on years they were never trained on. Every number is from saved results, with the honest limits spelled out." />
              <EvidencePanel />
            </>
          )}

          {view === "system" && (
            <>
              <Header eyebrow="System" title="What is running, live." subtitle="The loaded models, the pipeline behind each click, and the saved research results. Refreshes every few seconds." />
              <SystemPanel />
            </>
          )}

          {view === "about" && (
            <>
              <Header eyebrow="About" title="How to read VERITAS." subtitle="What the scores mean, what they do not mean, and how the models were built." />
              <About />
              <Limitations />
            </>
          )}

          <footer className="pt-4 text-xs text-slate-500">VERITAS research prototype. Nothing is stored unless you save a case, and nothing is used for training.</footer>
        </main>
      </div>
    </div>
  );
}
