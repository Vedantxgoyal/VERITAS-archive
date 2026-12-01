import { useState } from "react";
import Card from "@/components/ui/Card";
import { short } from "@/lib/format";
import type { Comparison } from "@/lib/types";
import { Key, shortName } from "./series";
import ScrollArea from "@/components/ui/ScrollArea";

const Flag = ({ children }: { children: string }) => <span className="ml-1 rounded-full bg-amber-400/15 px-1.5 text-[10px] text-amber-200">{children}</span>;

/** For one measure, each company's value against the spread of its own peers, all on one scale. */
function Distribution({ data, feature }: { data: Comparison; feature: string }) {
  const label = data.features.find((f) => f.feature === feature)!.label;
  const numbers = data.companies.flatMap((c) => {
    const v = c.values[feature];
    return [v?.value, v?.peer?.p10, v?.peer?.p90].filter((n): n is number => typeof n === "number");
  });
  const low = Math.min(...numbers);
  const high = Math.max(...numbers);
  const place = (n: number) => (high === low ? 50 : 2 + ((n - low) / (high - low)) * 96);
  return (
    <Card testId="distribution" eyebrow="Distribution" title={label} subtitle="Thin line: the middle 80% of peers. Box: the middle half. White tick: peer median. Lettered dot: the company.">
      {numbers.length === 0 ? (
        <p className="text-sm text-slate-300">No chosen company has this value.</p>
      ) : (
        <ul className="space-y-5">
          {data.companies.map((c, i) => {
            const v = c.values[feature];
            const p = v?.peer;
            return (
              <li key={c.id}>
                <p className="flex flex-wrap items-baseline justify-between gap-x-4 text-sm">
                  <span className="text-white">{shortName(c.name)}</span>
                  <span className="font-mono text-xs text-slate-300">
                    {v?.value === null || v === undefined ? "value missing" : `value ${short(v.value)}`}
                    {p ? ` · peer percentile ${Math.round(p.percentile)} · median ${short(p.median)} · ${p.with_value} with a value, ${p.missing} missing` : " · no peer comparison"}
                  </span>
                </p>
                <div className="relative mt-2 h-6" aria-hidden>
                  <span className="absolute inset-x-0 top-1/2 h-px bg-white/10" />
                  {p && (
                    <>
                      <span className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-white/35" style={{ left: `${place(p.p10)}%`, width: `${place(p.p90) - place(p.p10)}%` }} />
                      <span className="absolute inset-y-1 rounded-sm bg-white/15" style={{ left: `${place(p.p25)}%`, width: `${place(p.p75) - place(p.p25)}%` }} />
                      <span className="absolute inset-y-0.5 w-0.5 bg-white" style={{ left: `${place(p.median)}%` }} />
                    </>
                  )}
                  {typeof v?.value === "number" && (
                    <span className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2" style={{ left: `${place(v.value)}%` }}>
                      <Key position={i} />
                    </span>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {numbers.length > 0 && (
        <p className="mt-2 flex justify-between font-mono text-xs text-slate-400">
          <span>{short(low)}</span>
          <span>{short(high)}</span>
        </p>
      )}
    </Card>
  );
}

export default function RatiosView({ data }: { data: Comparison }) {
  const categories = [...new Set(data.features.map((f) => f.category))];
  const [category, setCategory] = useState(categories.includes("Profitability") ? "Profitability" : categories[0]);
  const features = data.features.filter((f) => f.category === category);
  const [feature, setFeature] = useState<string | null>(null);
  const shown = features.some((f) => f.feature === feature) ? feature! : features[0]?.feature;
  return (
    <>
      <Card testId="ratios" eyebrow="Ratios" title="Financial measures" subtitle="Value, with the percentile among that company's peers beneath it. A high percentile is neither good nor bad by itself. Choose a measure to see the spread.">
        <div className="mb-3 flex flex-wrap gap-2" role="group" aria-label="Measure group">
          {categories.map((c) => (
            <button key={c} type="button" aria-pressed={c === category} onClick={() => setCategory(c)} className={`rounded-full px-3 py-1.5 text-xs font-semibold ring-1 ${c === category ? "bg-brand-500/25 text-white ring-glow/50" : "text-slate-300 ring-white/15 hover:bg-white/10"}`}>
              {c}
            </button>
          ))}
        </div>
        <ScrollArea label="Financial measures of the chosen companies">
          <table aria-label="Financial measures of the chosen companies" className="w-full text-sm">
            <thead className="text-xs text-slate-400">
              <tr>
                <th className="py-1 pr-3 text-left font-medium">Measure</th>
                {data.companies.map((c, i) => (
                  <th key={c.id} className="px-2 py-1 text-right font-medium" title={shortName(c.name)}>
                    <span className="inline-flex items-center justify-end gap-1.5">
                      <Key position={i} />
                      <span className="hidden max-w-32 truncate text-slate-300 md:inline">{shortName(c.name)}</span>
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-white/10">
              {features.map((f) => (
                <tr key={f.feature} className={f.feature === shown ? "bg-brand-500/10" : undefined}>
                  <td className="py-2 pr-3">
                    <button type="button" aria-pressed={f.feature === shown} onClick={() => setFeature(f.feature)} className="py-1 text-left text-slate-100 hover:text-glow">
                      {f.label}
                    </button>
                  </td>
                  {data.companies.map((c) => {
                    const v = c.values[f.feature];
                    return (
                      <td key={c.id} className="px-2 py-2 text-right font-mono">
                        {v?.value === null || v === undefined ? (
                          <span className="text-slate-400">missing</span>
                        ) : (
                          <>
                            <span className="text-white">{short(v.value)}</span>
                            {v.clipped && <Flag>clipped</Flag>}
                          </>
                        )}
                        <span className="block text-xs text-slate-400">{v?.peer ? `P${Math.round(v.peer.percentile)}` : "-"}</span>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
        <p className="mt-3 text-xs text-slate-400">"Clipped" means the model moved the value to the edge of its training range; the value shown is the original.</p>
      </Card>
      {shown && <Distribution data={data} feature={shown} />}
    </>
  );
}
