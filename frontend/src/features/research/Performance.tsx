import { useState } from "react";
import Card from "@/components/ui/Card";
import Tabs from "@/components/ui/Tabs";
import type { ModelResults, SplitName, SplitResult } from "@/lib/types";
import { CUTS, metricLabel, metricValue, randomValue } from "./metrics";
import ScrollArea from "@/components/ui/ScrollArea";

export type SplitTab = "training" | SplitName;
export const SPLIT_TABS: [SplitTab, string][] = [["training", "Training"], ["validation", "Validation"], ["test", "Test"], ["late", "Late period"]];
const YEARS: Record<SplitTab, string> = { training: "FY1994-2001", validation: "FY2002-2003", test: "FY2004-2008", late: "FY2009-2011" };
const FIELD = "rounded-full border border-white/10 bg-black/40 px-4 py-2 text-sm text-ink";

/** One metric for each model, with its saved interval and where a random ranking would sit. */
function Chart({ block, metric }: { block: SplitResult; metric: string }) {
  const random = randomValue(metric, block.prevalence);
  const top = Math.max(random, ...block.models.map((m) => Math.max(m.metrics[metric] ?? 0, m.intervals[metric]?.[1] ?? 0))) * 1.08 || 1;
  const at = (v: number) => `${Math.min(100, (v / top) * 100)}%`;
  return (
    <ul className="space-y-3" aria-label={`${metricLabel(metric)} by model`}>
      {block.models.map((m) => {
        const v = m.metrics[metric];
        const range = m.intervals[metric];
        return (
          <li key={m.id} className="grid grid-cols-[minmax(0,17rem)_1fr_auto] items-center gap-3">
            <span className="text-sm text-slate-200">{m.name}</span>
            <span className="relative h-5" aria-hidden>
              <span className="absolute inset-y-1.5 left-0 w-full rounded-full bg-white/[0.07]" />
              {typeof v === "number" && <span className="absolute inset-y-1.5 left-0 rounded-full bg-brand-500" style={{ width: at(v) }} />}
              {range && (
                <span className="absolute top-1/2 h-0.5 bg-white" style={{ left: at(range[0]), width: `calc(${at(range[1])} - ${at(range[0])})` }} />
              )}
              <span className="absolute inset-y-0 w-px bg-amber-300" style={{ left: at(random) }} title="A random ranking" />
            </span>
            <span className="w-20 text-right font-mono text-sm text-white">{metricValue(metric, v)}</span>
          </li>
        );
      })}
      <li className="text-xs text-slate-400">
        White line: 95% interval, where saved. <span className="text-amber-300">Amber mark</span>: a random ranking ({metricValue(metric, random)}).
      </li>
    </ul>
  );
}

/** Four decimals, or five when a figure is so close to zero that four would hide which side it is on. */
const bound = (v: number) => v.toFixed(v !== 0 && Math.abs(v) < 0.00005 ? 5 : 4);

function Results({ block }: { block: SplitResult }) {
  const [cut, setCut] = useState<number>(5);
  const columns = ["pr_auc", "roc_auc", `precision_at_${cut}pct`, `recall_at_${cut}pct`, `lift_at_${cut}pct`];
  const [metric, setMetric] = useState("pr_auc");
  const shown = columns.includes(metric) ? metric : columns[0];
  return (
    <>
      <Card testId="split-results" eyebrow={`${SPLIT_TABS.find(([t]) => t === block.split)![1]} results`} title={`${block.rows.toLocaleString("en-US")} firm-years, ${block.positives} known cases (${(block.prevalence * 100).toFixed(2)}%)`} subtitle={block.role}>
        <label className="mb-3 flex items-center gap-2 text-xs text-slate-300">
          Alert budget for precision, recall and lift
          <select
            aria-label="Share of filings flagged"
            value={cut}
            onChange={(e) => {
              const next = Number(e.target.value);
              setCut(next);
              setMetric((m) => m.replace(/_at_\d+pct/, `_at_${next}pct`));
            }}
            className={FIELD}
          >
            {CUTS.map((k) => (
              <option key={k} value={k}>
                top {k}%
              </option>
            ))}
          </select>
        </label>
        <ScrollArea label="Model results">
          <table aria-label="Model results" className="w-full text-sm">
            <thead className="text-xs text-slate-400">
              <tr className="border-b border-white/10">
                <th className="py-2 pr-3 text-left font-medium">Model</th>
                {columns.map((c) => (
                  <th key={c} className="px-2 py-2 text-right font-medium">
                    <button type="button" aria-pressed={c === shown} onClick={() => setMetric(c)} className={`py-1 font-medium hover:text-white ${c === shown ? "text-glow" : ""}`}>
                      {metricLabel(c)}
                    </button>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.07]">
              {block.models.map((m) => (
                <tr key={m.id} data-testid={`model-${m.id}`}>
                  <td className="py-2 pr-3 font-semibold text-white">{m.name}</td>
                  {columns.map((c) => (
                    <td key={c} className="px-2 py-2 text-right font-mono">
                      <span className="text-slate-100">{metricValue(c, m.metrics[c])}</span>
                      {m.intervals[c] && (
                        <span className="block text-[11px] text-slate-400">
                          {metricValue(c, m.intervals[c][0])} to {metricValue(c, m.intervals[c][1])}
                        </span>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
        <p className="mb-4 mt-2 text-xs text-slate-400">PR-AUC is the primary metric. Choose a column heading to chart it. Intervals come from resampling whole firms.</p>
        <Chart block={block} metric={shown} />
      </Card>
      {block.comparisons.length > 0 && (
        <Card testId="comparisons" eyebrow="Differences" title="Is one model better than another?" subtitle="Paired difference on this split only. An interval that includes zero does not show a difference. No adjustment for multiple comparisons, and an interval that barely clears zero is borderline.">
          <ul className="space-y-2 text-sm">
            {block.comparisons
              .filter((c) => columns.includes(c.metric) || c.metric === "pr_auc")
              .map((c) => (
                <li key={`${c.metric}-${c.model}`} className="flex flex-wrap items-baseline justify-between gap-3 border-b border-white/[0.07] pb-2">
                  <span className="text-slate-200">
                    {c.model} minus {c.baseline}, {metricLabel(c.metric)}
                  </span>
                  <span className="font-mono text-xs text-slate-200">
                    {c.delta >= 0 ? "+" : ""}
                    {bound(c.delta)} [{bound(c.ci95[0])}, {bound(c.ci95[1])}] {c.ci95[0] <= 0 && c.ci95[1] >= 0 ? "includes zero" : "excludes zero"}
                  </span>
                </li>
              ))}
          </ul>
        </Card>
      )}
    </>
  );
}

interface Props {
  data: ModelResults;
  population: string;
  split: SplitTab;
  onChange: (population: string, split: SplitTab) => void;
}

/** One population and one split at a time, so figures from different rows are never side by side. */
export default function Performance({ data, population, split, onChange }: Props) {
  const chosen = data.populations.find((p) => p.id === population) ?? data.populations[0];
  const block = chosen.splits.find((s) => s.split === split);
  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <select aria-label="Which firm-years" value={chosen.id} onChange={(e) => onChange(e.target.value, split)} className={`${FIELD} max-w-full`}>
          {data.populations.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <span className="text-xs text-slate-400">{YEARS[split]}</span>
      </div>
      <Tabs label="Data split" panelId="split-panel" tabs={SPLIT_TABS} value={split} onChange={(s) => onChange(chosen.id, s)} />
      <div id="split-panel" role="tabpanel" aria-labelledby={`tab-${split}`} className="space-y-6">
        {split === "training" ? (
          <Card testId="training" eyebrow="Training" title="Performance not reported" subtitle={chosen.training.note}>
            {chosen.training.fit_sets && (
              <dl className="grid gap-3 text-sm sm:grid-cols-2">
                {(
                  [
                    ["tuning", "Fitted to choose settings (training years)"],
                    ["final", "Fitted for test scoring (training and validation years)"],
                  ] as const
                ).map(([k, label]) => (
                  <div key={k} className="glass-tile p-4">
                    <dt className="text-slate-400">{label}</dt>
                    <dd className="mt-1 text-white">
                      {chosen.training.fit_sets![k].rows.toLocaleString("en-US")} firm-years, {chosen.training.fit_sets![k].positives} known cases
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </Card>
        ) : block ? (
          <Results key={`${chosen.id}-${split}`} block={block} />
        ) : (
          <Card title="Not available" subtitle="No saved results for this split were found." />
        )}
      </div>
    </>
  );
}
