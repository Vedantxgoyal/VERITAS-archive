import { useState } from "react";
import Card from "@/components/ui/Card";
import { fmtPct, money } from "@/lib/format";
import type { CompareCompany, ProfileYear } from "@/lib/types";
import { colorOf, Key, letterOf, shortName } from "./series";
import ScrollArea from "@/components/ui/ScrollArea";

type Metric = "percentile" | "total_assets" | "sales" | "net_income";
const METRICS: [Metric, string][] = [
  ["percentile", "Fusion percentile"],
  ["total_assets", "Total assets (US$ m)"],
  ["sales", "Sales (US$ m)"],
  ["net_income", "Net income (US$ m)"],
];

const valueOf = (y: ProfileYear, metric: Metric) => (metric === "percentile" ? (y.score?.fusion_percentile ?? null) : y.facts[metric]);
const format = (v: number, metric: Metric) => (metric === "percentile" ? fmtPct(v) : money(v));

/**
 * Two points are joined only when they are consecutive years, both have a value and, for scores, both are the
 * same kind of year. Nothing is drawn across a year without a value.
 */
export function joined(a: ProfileYear, b: ProfileYear, metric: Metric): boolean {
  return b.fiscal_year - a.fiscal_year === 1 && valueOf(a, metric) !== null && valueOf(b, metric) !== null && (metric !== "percentile" || a.status === b.status);
}

const W = 760;
const H = 300;
const M = { l: 62, r: 14, t: 14, b: 40 };

export default function HistoryView({ companies }: { companies: CompareCompany[] }) {
  const [metric, setMetric] = useState<Metric>("percentile");
  const [hidden, setHidden] = useState<string[]>([]);
  const withHistory = companies.map((c, position) => ({ c, position })).filter(({ c }) => c.history?.length);
  const shown = withHistory.filter(({ c }) => !hidden.includes(c.id));
  const without = companies.filter((c) => !c.history?.length);
  if (withHistory.length === 0)
    return <Card title="No history" subtitle="None of the chosen companies has a multi-year profile. Profiles exist only for the real example companies." />;

  const years = withHistory.flatMap(({ c }) => c.history!.map((y) => y.fiscal_year));
  const first = Math.min(...years);
  const last = Math.max(...years);
  const values = shown.flatMap(({ c }) => c.history!.map((y) => valueOf(y, metric))).filter((v): v is number => v !== null);
  const low = metric === "percentile" ? 0 : Math.min(0, ...values);
  const high = metric === "percentile" ? 100 : Math.max(1, ...values);
  const x = (year: number) => M.l + ((year - first + 0.5) / (last - first + 1)) * (W - M.l - M.r);
  const y = (v: number) => M.t + (1 - (v - low) / (high - low)) * (H - M.t - M.b);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => low + t * (high - low));
  const title = METRICS.find(([m]) => m === metric)![1];
  const all = [...new Set(years)].sort((a, b) => a - b);

  return (
    <>
      <Card testId="history-compare" eyebrow="History" title={`${title} by year`} subtitle={metric === "percentile" ? "Hollow marks are years used to fit the model. Research test years are not scored. Gaps are not filled." : "Reported figures from the research dataset. Missing years are left as gaps."}>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <select aria-label="Measure over time" value={metric} onChange={(e) => setMetric(e.target.value as Metric)} className="rounded-full border border-white/10 bg-black/40 px-4 py-2 text-sm text-ink">
            {METRICS.map(([m, label]) => (
              <option key={m} value={m}>
                {label}
              </option>
            ))}
          </select>
          {withHistory.map(({ c, position }) => {
            const on = !hidden.includes(c.id);
            return (
              <button key={c.id} type="button" aria-pressed={on} onClick={() => setHidden(on ? [...hidden, c.id] : hidden.filter((h) => h !== c.id))} className={`flex items-center gap-2 rounded-full py-1 pl-1 pr-3 text-xs ring-1 ring-white/15 ${on ? "text-white" : "text-slate-500 line-through"}`}>
                <Key position={position} />
                {shortName(c.name)}
              </button>
            );
          })}
        </div>
        <ScrollArea label="Chart of the chosen companies">
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[34rem]" role="img" aria-label={`${title} by fiscal year`}>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={M.l} x2={W - M.r} y1={y(t)} y2={y(t)} stroke="rgba(255,255,255,0.1)" />
                <text x={M.l - 6} y={y(t) + 3} fontSize="10" fill="#94a3b8" textAnchor="end">{money(t)}</text>
              </g>
            ))}
            {all.map((year) => (
              <text key={year} x={x(year)} y={H - 10} fontSize="9" fill="#94a3b8" textAnchor="end" transform={`rotate(-50 ${x(year)} ${H - 10})`}>{year}</text>
            ))}
            {shown.map(({ c, position }) => (
              <g key={c.id} data-series={c.id}>
                {c.history!.slice(1).map((row, i) => {
                  const before = c.history![i];
                  return joined(before, row, metric) ? (
                    <line key={row.fiscal_year} data-segment={`${before.fiscal_year}-${row.fiscal_year}`} x1={x(before.fiscal_year)} y1={y(valueOf(before, metric)!)} x2={x(row.fiscal_year)} y2={y(valueOf(row, metric)!)} stroke={colorOf(position)} strokeWidth="1.8" />
                  ) : null;
                })}
                {c.history!.map((row) => {
                  const v = valueOf(row, metric);
                  if (v === null) return null;
                  const hollow = metric === "percentile" && row.status === "in_sample";
                  return (
                    <circle key={row.fiscal_year} cx={x(row.fiscal_year)} cy={y(v)} r="4" fill={hollow ? "#080a0f" : colorOf(position)} stroke={colorOf(position)} strokeWidth="1.8">
                      <title>{`${letterOf(position)}. ${shortName(c.name)}, FY${row.fiscal_year}: ${format(v, metric)}${metric === "percentile" ? ` (${row.status === "in_sample" ? "in-sample" : "unused year"})` : ""}`}</title>
                    </circle>
                  );
                })}
              </g>
            ))}
          </svg>
        </ScrollArea>
        {without.length > 0 && <p className="mt-2 text-xs text-slate-400">No profile: {without.map((c) => shortName(c.name)).join(", ")}.</p>}
      </Card>

      <Card eyebrow="Values" title="The same figures as a table">
        <ScrollArea label="Chosen companies by fiscal year" className="max-h-96 overflow-auto">
          <table aria-label="Chosen companies by fiscal year" className="w-full text-sm">
            <thead className="sticky top-0 bg-surface text-xs text-slate-400">
              <tr>
                <th className="py-1 pr-3 text-left font-medium">Fiscal year</th>
                {withHistory.map(({ c, position }) => (
                  <th key={c.id} className="px-2 py-1 text-right font-medium" title={shortName(c.name)}>
                    <span className="inline-flex justify-end">
                      <Key position={position} />
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-white/10">
              {all.map((year) => (
                <tr key={year} data-testid={`compare-year-${year}`}>
                  <td className="py-1.5 pr-3 font-mono text-slate-200">{year}</td>
                  {withHistory.map(({ c }) => {
                    const row = c.history!.find((r) => r.fiscal_year === year);
                    const v = row ? valueOf(row, metric) : null;
                    return (
                      <td key={c.id} className="px-2 py-1.5 text-right font-mono">
                        {v !== null ? (
                          <span className={metric === "percentile" && row!.status === "in_sample" ? "italic text-amber-100/80" : "text-white"}>{format(v, metric)}</span>
                        ) : (
                          <span className="text-xs text-slate-400" title={row?.note}>
                            {!row ? "not in data" : metric !== "percentile" ? "missing" : row.status === "withheld" ? "withheld" : "no score"}
                          </span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
        {metric === "percentile" && <p className="mt-2 text-xs text-amber-200">Italic values are in-sample and must not be compared with unused years.</p>}
      </Card>
    </>
  );
}
