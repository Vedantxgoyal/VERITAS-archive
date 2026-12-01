import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { loadDemoCompanies, type DemoCompany } from "../../demo";
import { fetchHealth, investigate, messageOf, predict, saveCase } from "@/api/client";
import type { CompareRow } from "@/components/CompareTable";
import type { Health } from "@/components/shell/Sidebar";
import { useToast } from "@/components/ui/Toast";
import { downloadCaseFile } from "@/lib/download";
import { buildRequest, hasProblems, toDraft, validate, type Draft, type Problems } from "@/lib/payload";
import type { Investigation, PredictRequest, PredictResponse, SavedCase } from "@/lib/types";

type Status = "idle" | "loading" | "success" | "error";
export type EvidenceAction = "evidence" | "file" | "case";

/** What has been fetched or saved for one analysed request. A new analysis starts it empty. */
interface Followup {
  id: number;
  investigation: Investigation | null;
  savedId: number | null;
  busy: EvidenceAction | null;
  error: string | null;
}

const NO_FOLLOWUP: Followup = { id: 0, investigation: null, savedId: null, busy: null, error: null };

/** Everything the user has entered and received. It lives above the routes, so changing page loses nothing. */
function useAnalysisState() {
  const toast = useToast();
  const [current, setCurrent] = useState<Draft>({});
  const [previous, setPrevious] = useState<Draft>({});
  const [ratios, setRatios] = useState<Draft>({});
  const [mda, setMdaText] = useState("");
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
  const [compareError, setCompareError] = useState<string | null>(null);
  const [followup, setFollowup] = useState<Followup>(NO_FOLLOWUP);
  const analyses = useRef(0);
  const [savedCompanies, setSavedCompanies] = useState<Record<string, number>>({});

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

  const setMda = (value: string) => {
    setMdaText(value);
    setActive(null);
    setProblems((p) => (p.mda ? { ...p, mda: undefined } : p));
  };

  const analyze = async (cur: Draft = current, prev: Draft = previous, text: string = mda, rat: Draft = ratios) => {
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
      const id = ++analyses.current;
      setAnalysed({ request, id });
      setFollowup({ ...NO_FOLLOWUP, id });
      setStatus("success");
    } catch (e) {
      setResult(null);
      setError(messageOf(e));
      setStatus("error");
    }
  };

  const fill = (cur: Draft, prev: Draft, rat: Draft, text: string, company: DemoCompany | null) => {
    setCurrent(cur);
    setPrevious(prev);
    setRatios(rat);
    setMdaText(text);
    setActive(company);
    void analyze(cur, prev, text, rat);
  };

  const pick = (c: DemoCompany) => fill(c.current, c.previous, c.ratios, c.mdaText, c);

  const openCase = (saved: SavedCase) => {
    const { request } = saved;
    const company = (saved.snapshot.matched_example && demos.find((d) => d.name === saved.company)) || null;
    fill(toDraft(request.financial_features), toDraft(request.previous_year_features), toDraft(request.supplied_ratios), request.mda_text, company);
  };

  /** Evidence, case file or saved case for exactly the request that produced the result on screen. */
  const follow = async (kind: EvidenceAction) => {
    if (!analysed || followup.busy) return;
    const { request, id } = analysed;
    const name = active?.name;
    // a reply for an earlier analysis is dropped
    const update = (change: Partial<Followup>) => setFollowup((f) => (f.id === id ? { ...f, ...change } : f));
    update({ busy: kind, error: null });
    try {
      if (kind === "evidence") update({ investigation: (await investigate(request)).investigation });
      else if (kind === "case") {
        const saved = await saveCase(request);
        update({ savedId: saved.id });
        toast(`Case ${saved.id} saved`);
      } else {
        await downloadCaseFile(request, name);
        toast("Case file downloaded");
      }
    } catch (e) {
      update({ error: messageOf(e) });
    } finally {
      update({ busy: null });
    }
  };

  /** Remembered here so that leaving a company page and returning does not offer to save it twice. */
  const saveCompany = async (companyId: string, request: PredictRequest) => {
    const saved = await saveCase(request);
    setSavedCompanies((all) => ({ ...all, [companyId]: saved.id }));
    toast(`Case ${saved.id} saved`);
  };

  const compareAll = async () => {
    if (loading || demos.length === 0) return;
    setCompareError(null);
    setRows([]);
    const out: CompareRow[] = [];
    try {
      for (const [i, c] of demos.entries()) {
        setComparing(`Analyzing ${i + 1} of ${demos.length}...`);
        out.push({ id: c.id, name: c.name, real: c.real, result: await predict(buildRequest(c.current, c.previous, c.mdaText, c.ratios)) });
      }
      setRows(out);
    } catch (e) {
      setCompareError(messageOf(e));
    } finally {
      setComparing(null);
    }
  };

  return {
    current, previous, ratios, mda, problems, status, result, error, analysed, health, demos, disclaimer, realNote, active,
    rows, comparing, compareError, followup, savedCompanies, loading, edit, setMda, analyze, pick, openCase, follow, saveCompany, compareAll,
  };
}

const AnalysisContext = createContext<ReturnType<typeof useAnalysisState> | null>(null);

export function AnalysisProvider({ children }: { children: ReactNode }) {
  return <AnalysisContext.Provider value={useAnalysisState()}>{children}</AnalysisContext.Provider>;
}

export function useAnalysis() {
  const value = useContext(AnalysisContext);
  if (!value) throw new Error("useAnalysis needs AnalysisProvider");
  return value;
}
