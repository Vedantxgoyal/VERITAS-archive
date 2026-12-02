import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { short, signed, tone } from "@/lib/format";
import type { Investigation, Passage } from "@/lib/types";
import { useAnalysis } from "@/state/analysis";
import { buttonClass } from "./ui/button";
import Card from "./ui/Card";
import { ErrorState } from "./ui/States";
import ScrollArea from "@/components/ui/ScrollArea";
import { PUBLIC_DEMO } from "@/lib/publicDemo";


function Highlighted({ passage }: { passage: Passage }) {
  const parts: ReactNode[] = [];
  // Offsets from the API count characters (code points), so split the text the same way.
  const chars = Array.from(passage.text);
  const slice = (a: number, b?: number) => chars.slice(a, b).join("");
  let last = 0;
  for (const [a, b] of passage.highlights) {
    parts.push(slice(last, a));
    parts.push(
      <mark key={a} className="rounded bg-glow/20 px-0.5 text-white">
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
      <h3 className="mb-2 text-sm font-semibold text-white">{title}</h3>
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
            <ScrollArea label={`Passage ${p.index} text`} className="mt-2 max-h-48 overflow-y-auto">
              <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-200">
                <Highlighted passage={p} />
              </p>
            </ScrollArea>
            <p className="mt-2 text-xs text-slate-400">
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
        <p className="mb-3 text-xs text-slate-400">
          {source.company}. {source.description}
          {source.filing && ` Filing ${source.filing.filename} (CIK ${source.filing.cik}).`}
        </p>
        <table aria-label="Score contributions by group" className="w-full text-sm">
          <tbody className="divide-y divide-white/10">
            {reasons.groups.map((g) => (
              <tr key={g.group}>
                <th scope="row" className="py-2 text-left font-normal text-slate-200">{g.group}</th>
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
          <ScrollArea label="Comparison with peers">
            <p className="mb-2 text-xs text-slate-400">
              {peers.peers} peers in FY{peers.fiscal_year}.
            </p>
            <table aria-label="Comparison with peers" className="w-full text-sm">
              <thead className="text-left text-xs text-slate-400">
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
          </ScrollArea>
        )}
      </Card>

      <Card eyebrow="Evidence" title="Where the influential wording is" subtitle={`${passages.method} ${passages.generic_rule}`}>
        <p className="mb-4 text-xs text-slate-400">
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

/** Evidence, case file and saving for exactly the request that produced the result on screen. */
export default function InvestigationPanel({ onOpenCase }: { onOpenCase: (id: number) => void }) {
  const { followup, follow } = useAnalysis();
  const { investigation, savedId, busy, error } = followup;

  return (
    <div className="space-y-6" data-testid="investigation">
      <div className="flex flex-wrap items-center gap-3">
        {!investigation && (
          <button type="button" className={buttonClass()} disabled={busy !== null} onClick={() => void follow("evidence")}>
            {busy === "evidence" ? "Gathering evidence..." : "Show the evidence"}
          </button>
        )}
        <button type="button" className={buttonClass("quiet")} disabled={busy !== null} onClick={() => void follow("file")}>
          {busy === "file" ? "Preparing..." : "Download case file"}
        </button>
        {PUBLIC_DEMO ? null : savedId === null ? (
          <button type="button" className={buttonClass("quiet")} disabled={busy !== null} onClick={() => void follow("case")}>
            {busy === "case" ? "Saving..." : "Save case"}
          </button>
        ) : (
          <button type="button" className={buttonClass("quiet")} onClick={() => onOpenCase(savedId)}>
            Saved as case {savedId}. Open cases
          </button>
        )}
        <Link to="/evidence/current" className={buttonClass("quiet")}>
          Open in Evidence explorer
        </Link>
        <Link to="/ask/current" className={buttonClass("quiet")}>
          Ask this filing
        </Link>
        <span className="text-xs text-slate-400">The case file is a web page: open it and print to save a PDF.</span>
      </div>
      {error && <ErrorState message={error} />}
      {investigation && <Report inv={investigation} />}
    </div>
  );
}
