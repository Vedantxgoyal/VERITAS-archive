import { useEffect, useRef, useState } from "react";
import { loadDemoCompanies, type DemoCompany } from "../demo";
import { ApiError, fetchHealth, predict, UNAVAILABLE_MESSAGE } from "./api/client";
import CompareTable, { type CompareRow } from "./components/CompareTable";
import FinancialForm from "./components/FinancialForm";
import Limitations from "./components/Limitations";
import MdaInput from "./components/MdaInput";
import PresetGallery from "./components/PresetGallery";
import ResultsDashboard from "./components/ResultsDashboard";
import SystemPanel from "./components/SystemPanel";
import { buildRequest, hasProblems, validate, type Draft, type Problems } from "./lib/payload";
import type { PredictResponse } from "./lib/types";

type Status = "idle" | "loading" | "success" | "error";
type Health = "checking" | "ok" | "down";
type Tab = "analyze" | "system";

const messageOf = (e: unknown) => (e instanceof ApiError ? e.message : UNAVAILABLE_MESSAGE);

function Logo() {
  return (
    <svg width="34" height="34" viewBox="0 0 32 32" aria-hidden>
      <rect width="32" height="32" rx="8" fill="#4f46e5" />
      <path d="M16 6l9 3.5v6.2c0 5.2-3.6 8.9-9 10.3-5.4-1.4-9-5.1-9-10.3V9.5L16 6z" fill="none" stroke="#fff" strokeWidth="1.8" strokeLinejoin="round" />
      <path d="M12 16l3 3 5-6" fill="none" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function App() {
  const [tab, setTab] = useState<Tab>("analyze");
  const [current, setCurrent] = useState<Draft>({});
  const [previous, setPrevious] = useState<Draft>({});
  const [ratios, setRatios] = useState<Draft>({});
  const [mda, setMda] = useState("");
  const [problems, setProblems] = useState<Problems>({ fields: {} });
  const [status, setStatus] = useState<Status>("idle");
  const [result, setResult] = useState<PredictResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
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
      setResult(await predict(buildRequest(cur, prev, text, rat)));
      setStatus("success");
      setTimeout(() => resultRef.current?.scrollIntoView?.({ behavior: "smooth", block: "start" }), 50);
    } catch (e) {
      setResult(null);
      setError(messageOf(e));
      setStatus("error");
    }
  };

  const pick = (c: DemoCompany) => {
    setCurrent(c.current);
    setPrevious(c.previous);
    setRatios(c.ratios);
    setMda(c.mdaText);
    setActive(c);
    void analyze(c.current, c.previous, c.mdaText, c.ratios);
  };

  const compareAll = async () => {
    if (loading || demos.length === 0) return;
    setError(null);
    setRows([]);
    const out: CompareRow[] = [];
    try {
      for (const [i, c] of demos.entries()) {
        setComparing(`Analyzing ${i + 1}/${demos.length}...`);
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

  const statusChip =
    health === "ok" ? ["Models loaded", "bg-emerald-500/15 text-emerald-300 ring-emerald-400/30"] : health === "down" ? ["API unavailable", "bg-red-500/15 text-red-300 ring-red-400/30"] : ["Checking API", "bg-slate-500/20 text-slate-300 ring-slate-400/30"];

  return (
    <div className="min-h-screen bg-slate-950 font-sans text-slate-100">
      <header className="border-b-4 border-indigo-500 bg-slate-900 text-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-4">
          <div className="flex items-center gap-3">
            <Logo />
            <div>
              <h1 className="text-xl font-bold leading-none tracking-tight">VERITAS</h1>
              <p className="mt-1 text-xs text-slate-400">Corporate Fraud Risk Intelligence</p>
            </div>
          </div>
          <nav className="flex gap-1 rounded-lg bg-white/5 p-1 text-sm" aria-label="Sections">
            {([["analyze", "Analyze"], ["system", "System"]] as const).map(([id, label]) => (
              <button key={id} type="button" onClick={() => setTab(id)} aria-current={tab === id ? "page" : undefined}
                className={`rounded-md px-4 py-1.5 font-medium transition ${tab === id ? "bg-indigo-600 text-white" : "text-slate-300 hover:text-white"}`}>
                {label}
              </button>
            ))}
          </nav>
          <span className={`rounded-full px-3 py-1 text-xs font-medium ring-1 ${statusChip[1]}`} data-testid="api-status">
            {statusChip[0]}
          </span>
        </div>
        <div className="bg-amber-400/10 px-5 py-1.5 text-center text-xs text-amber-200">
          Research prototype: historical risk classification, not a determination of fraud
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-5 px-5 py-8">
        {tab === "system" ? (
          <SystemPanel />
        ) : (
          <>
            <div>
              <h2 className="text-3xl font-bold tracking-tight text-slate-100">Does this filing look risky, historically?</h2>
              <p className="mt-2 max-w-3xl text-slate-400">
                VERITAS combines a company's financial statement items with the text of its MD&amp;A. A financial model, a language model of the text and a
                fusion of both were trained on retrospectively labelled filings. Pick an example below, or enter your own values.
              </p>
            </div>

            <PresetGallery companies={demos} activeId={active?.id ?? null} disabled={loading} disclaimer={disclaimer} realNote={realNote} onPick={pick} onCompareAll={compareAll} comparing={comparing} />

            {rows.length > 0 && (
              <CompareTable rows={rows} onSelect={(id) => { const c = demos.find((d) => d.id === id); if (c) pick(c); }} />
            )}

            <div className="grid gap-5 lg:grid-cols-12">
              <div className="lg:col-span-7">
                <FinancialForm current={current} previous={previous} ratios={ratios} problems={problems} onChange={edit} disabled={loading} />
              </div>
              <div className="lg:col-span-5">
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
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-4">
              <button type="button" onClick={() => void analyze(current, previous, mda, ratios)} disabled={loading}
                className="rounded-xl bg-indigo-600 px-8 py-3.5 text-base font-bold tracking-wide text-white shadow-md shadow-indigo-900/40 transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60">
                ANALYZE FRAUD RISK
              </button>
              {status === "loading" && (
                <p role="status" className="text-sm text-slate-400">
                  Analyzing financial and textual information...
                </p>
              )}
              {hasProblems(problems) && !loading && <p className="text-sm text-red-400">Please fix the highlighted inputs.</p>}
            </div>

            {error && (
              <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
                {error}
              </div>
            )}

            <div ref={resultRef}>{result && status === "success" && <ResultsDashboard r={result} real={active?.real} company={active?.name.replace(" (synthetic)", "")} />}</div>
            <Limitations extra={result?.limitations.slice(1)} />
          </>
        )}
      </main>
      <footer className="mx-auto max-w-7xl px-5 pb-8 text-xs text-slate-400">VERITAS research prototype. Inference only: nothing you enter is stored or used for training.</footer>
    </div>
  );
}
