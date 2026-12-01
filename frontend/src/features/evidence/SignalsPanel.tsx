import { useState } from "react";
import RiskBadge from "@/components/ui/RiskBadge";
import { fmtPct, signed, tone } from "@/lib/format";
import type { InvestigateResponse, PassageIndex } from "@/lib/types";

export type Selection = { type: "term"; term: string } | { type: "factor"; feature: string } | null;

const ITEM = "flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-sm transition hover:bg-white/[0.07]";
const ACTIVE = "bg-brand-500/20 ring-1 ring-glow/50";

interface Props {
  data: InvestigateResponse;
  index: PassageIndex;
  selection: Selection;
  onSelect: (next: Selection) => void;
}

/** The risk signals and what moved them. Choosing one drives the other two panels. */
export default function SignalsPanel({ data, index, selection, onSelect }: Props) {
  const [allFactors, setAllFactors] = useState(false);
  const [generic, setGeneric] = useState(false);
  const { result, investigation } = data;
  const supplied = investigation.factors.filter((f) => !f.feature.endsWith("__missing"));
  const factors = allFactors ? supplied : supplied.slice(0, 8);
  const terms = index.terms.filter((t) => generic || !t.generic);

  return (
    <div className="space-y-5">
      <section aria-label="Risk signals">
        <h2 className="label-eyebrow mb-2">Risk signals</h2>
        <RiskBadge level={result.risk_level} className="px-3 py-1 text-xs uppercase">
          {result.risk_level} risk rank
        </RiskBadge>
        <dl className="mt-3 space-y-1 text-sm">
          {(
            [
              ["Fusion", result.fusion_percentile],
              ["Financial", result.financial_percentile],
              ["MD&A text", result.nlp_percentile],
            ] as const
          ).map(([name, pct]) => (
            <div key={name} className="flex justify-between">
              <dt className="text-slate-400">{name} percentile</dt>
              <dd className="font-mono text-white">{fmtPct(pct)}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section aria-label="Text contributors">
        <h2 className="label-eyebrow mb-1">Text contributors</h2>
        <label className="mb-1 flex items-center gap-2 text-xs text-slate-400">
          <input type="checkbox" checked={generic} onChange={(e) => setGeneric(e.target.checked)} />
          Include generic and size words
        </label>
        <ul>
          {terms.map((t) => {
            const on = selection?.type === "term" && selection.term === t.term;
            return (
              <li key={t.term}>
                <button type="button" aria-pressed={on} className={`${ITEM} ${on ? ACTIVE : ""}`} onClick={() => onSelect(on ? null : { type: "term", term: t.term })}>
                  <span className="text-slate-100">
                    {t.term} <span className="text-xs text-slate-400">×{t.spans.length}</span>
                  </span>
                  <span className={`font-mono text-xs ${tone(t.contribution)}`}>{signed(t.contribution, 3)}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </section>

      <section aria-label="Financial contributors">
        <h2 className="label-eyebrow mb-1">Financial contributors</h2>
        <ul>
          {factors.map((f) => {
            const on = selection?.type === "factor" && selection.feature === f.feature;
            return (
              <li key={f.feature}>
                <button type="button" aria-pressed={on} className={`${ITEM} ${on ? ACTIVE : ""}`} onClick={() => onSelect(on ? null : { type: "factor", feature: f.feature })}>
                  <span className="text-slate-100">{f.label}</span>
                  <span className={`shrink-0 font-mono text-xs ${tone(f.contribution)}`}>{signed(f.contribution)}</span>
                </button>
              </li>
            );
          })}
        </ul>
        {supplied.length > 8 && (
          <button type="button" className="mt-1 px-2.5 py-1 text-xs text-glow underline underline-offset-2" onClick={() => setAllFactors(!allFactors)}>
            {allFactors ? "Show the largest 8" : `Show all ${supplied.length}`}
          </button>
        )}
      </section>
    </div>
  );
}
