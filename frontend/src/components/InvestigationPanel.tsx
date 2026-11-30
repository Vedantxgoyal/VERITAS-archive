import { useState, type ReactNode } from "react";
import { fetchCaseFile, investigate, messageOf, saveCase } from "@/api/client";
import type { Investigation, Passage, PredictRequest } from "@/lib/types";
import { Card } from "./ResultsDashboard";

const signed = (v: number, d = 3) => (v >= 0 ? "+" : "-") + Math.abs(v).toFixed(d);
const short = (v: number | null) => (v === null ? "-" : String(Number(v.toPrecision(4))));
const tone = (v: number) => (v > 0 ? "text-red-300" : "text-emerald-300");

const BUTTON =
  "rounded-2xl bg-gradient-to-b from-indigo-400 to-indigo-600 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-900/50 transition duration-300 hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-60";

function Highlighted({ passage }: { passage: Passage }) {
  const parts: ReactNode[] = [];
  // Offsets from the API count characters (code points), so split the text the same way.
  const chars = Array.from(passage.text);
  const slice = (a: number, b?: number) => chars.slice(a, b).join("");
  let last = 0;
  for (const [a, b] of passage.highlights) {
    parts.push(slice(last, a));
    parts.push(
      <mark key={a} className="rounded bg-amber-300/25 px-0.5 text-amber-100">
        {slice(a, b)}
      </mark>,
    );
    last = b;
  }
  parts.push(slice(last));
  return <>{parts}</>;
}

function PassageList({ title, items, empty }: { title: string; items: Passage[]; empty: string }) {
  return (
    <div>
      <h4 className="mb-2 text-sm font-semibold text-white">{title}</h4>
      {items.length === 0 && <p className="text-sm text-slate-400">{empty}</p>}
      <ul className="space-y-3">
        {items.map((p) => (
          <li key={p.index} className="glass-tile p-4" data-testid="passage">
            <p className="flex flex-wrap justify-between gap-2 font-mono text-xs text-slate-400">
              <span>
                Passage {p.index}, characters {p.start.toLocaleString("en-US")}-{p.end.toLocaleString("en-US")}
              </span>
              <span className={tone(p.contribution)}>{signed(p.contribution, 4)}</span>
            </p>
            <p className="mt-2 max-h-48 overflow-y-auto whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-200">
              <Highlighted passage={p} />
            </p>
            <p className="mt-2 text-xs text-slate-500">
              Terms: {p.terms.map((t) => `"${t.term}" ${signed(t.contribution, 4)}`).join(", ")}. With generic terms: {signed(p.contribution_with_generic_terms, 4)}.
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Report({ inv }: { inv: Investigation }) {
  const { reasons, passages, peers, source } = inv;
  const flagged = inv.factors.slice(0, 10).filter((f) => f.estimated || f.clipped);
  return (
    <div className="space-y-6">
      <Card eyebrow="Evidence" title="What moved the score" subtitle={reasons.note}>
        <p className="mb-3 text-xs text-slate-500">
          {source.company}. {source.description}
          {source.filing && ` Filing ${source.filing.filename} (CIK ${source.filing.cik}).`}
        </p>
        <table className="w-full text-sm">
          <tbody className="divide-y divide-white/10">
            {reasons.groups.map((g) => (
              <tr key={g.group}>
                <td className="py-2 text-slate-200">{g.group}</td>
                <td className={`py-2 text-right font-mono ${tone(g.contribution)}`}>{signed(g.contribution)}</td>
                <td className="py-2 text-right font-mono text-slate-400">{Math.round(100 * g.share_of_movement)}%</td>
              </tr>
            ))}
            <tr>
              <td className="py-2 text-slate-400">Intercept (starting point)</td>
              <td className="py-2 text-right font-mono text-slate-400">{signed(reasons.intercept)}</td>
              <td />
            </tr>
            <tr>
              <td className="py-2 font-semibold text-white">Fusion score</td>
              <td className="py-2 text-right font-mono font-semibold text-white">{signed(reasons.fusion_score)}</td>
              <td />
            </tr>
          </tbody>
        </table>
        {flagged.length > 0 && (
          <p className="mt-3 text-xs text-amber-200">
            Among the ten largest factors: {flagged.map((f) => `${f.label} (${f.estimated ? "estimated from the training median" : "clipped to the training range"})`).join("; ")}.
          </p>
        )}
      </Card>

      <Card eyebrow="Evidence" title="Compared with similar companies" subtitle={peers.definition}>
        {!peers.available ? (
          <p className="text-sm text-slate-400">No peer comparison: {peers.reason}</p>
        ) : (
          <div className="overflow-x-auto">
            <p className="mb-2 text-xs text-slate-400">
              {peers.peers} peers in FY{peers.fiscal_year}.
            </p>
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-slate-500">
                <tr>
                  <th className="py-1">Measure</th>
                  <th className="py-1 text-right">Company</th>
                  <th className="py-1 text-right">Peer median</th>
                  <th className="py-1 text-right">Percentile</th>
                  <th className="py-1 text-right">Missing</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/10">
                {peers.features.map((f) => (
                  <tr key={f.feature}>
                    <td className="py-1.5 text-slate-200">{f.label}</td>
                    <td className="py-1.5 text-right font-mono">{short(f.value)}</td>
                    <td className="py-1.5 text-right font-mono">{short(f.peer_median)}</td>
                    <td className="py-1.5 text-right font-mono">{f.percentile === null ? "too few" : Math.round(f.percentile)}</td>
                    <td className="py-1.5 text-right font-mono text-slate-400">{f.peers_missing}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card eyebrow="Evidence" title="Where the influential wording is" subtitle={`${passages.method} ${passages.generic_rule}`}>
        <p className="mb-4 text-xs text-slate-500">
          {passages.passages_total} passages. Generic terms account for {signed(passages.generic_total, 4)} of the {signed(passages.term_total, 4)} term total (text-model units).
        </p>
        <div className="space-y-6">
          <PassageList title="Wording that raised the text score" items={passages.raising} empty="No passage raised the text score through non-generic terms." />
          <PassageList title="Wording that lowered the text score" items={passages.lowering} empty="No passage lowered the text score through non-generic terms." />
        </div>
      </Card>
    </div>
  );
}

/** Loads the evidence for exactly the request that produced the result on screen. */
export default function InvestigationPanel({ request, name, onOpenCases }: { request: PredictRequest; name?: string; onOpenCases: () => void }) {
  const [inv, setInv] = useState<Investigation | null>(null);
  const [busy, setBusy] = useState<"evidence" | "file" | "case" | null>(null);
  const [savedId, setSavedId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = async (kind: "evidence" | "file" | "case") => {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "evidence") setInv((await investigate(request)).investigation);
      else if (kind === "case") setSavedId((await saveCase(request)).id);
      else {
        const url = URL.createObjectURL(new Blob([await fetchCaseFile(request)], { type: "text/html" }));
        const link = document.createElement("a");
        link.href = url;
        link.download = `veritas-case-${(name ?? "company").toLowerCase().replace(/[^a-z0-9]+/g, "-")}.html`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-6" data-testid="investigation">
      <div className="flex flex-wrap items-center gap-3">
        {!inv && (
          <button type="button" className={BUTTON} disabled={busy !== null} onClick={() => void run("evidence")}>
            {busy === "evidence" ? "Gathering evidence..." : "Show the evidence"}
          </button>
        )}
        <button type="button" className={BUTTON} disabled={busy !== null} onClick={() => void run("file")}>
          {busy === "file" ? "Preparing..." : "Download case file"}
        </button>
        {savedId === null ? (
          <button type="button" className={BUTTON} disabled={busy !== null} onClick={() => void run("case")}>
            {busy === "case" ? "Saving..." : "Save case"}
          </button>
        ) : (
          <button type="button" className={BUTTON} onClick={onOpenCases}>
            Saved as case {savedId}. Open cases
          </button>
        )}
        <span className="text-xs text-slate-500">The case file is a web page: open it and print to save a PDF.</span>
      </div>
      {error && (
        <div role="alert" className="rounded-2xl border border-red-400/40 bg-red-500/10 p-4 text-sm text-red-200">
          {error}
        </div>
      )}
      {inv && <Report inv={inv} />}
    </div>
  );
}
