import { useState } from "react";
import { Link } from "react-router-dom";
import Card from "@/components/ui/Card";
import RiskBadge from "@/components/ui/RiskBadge";
import { fmtPct } from "@/lib/format";
import type { CompanyRow } from "@/lib/types";
import ScatterPlot from "./ScatterPlot";
import { colorOf, letterOf, MAX_COMPANIES, shortName } from "./series";
import ScrollArea from "@/components/ui/ScrollArea";

type Key = "fusion_percentile" | "financial_percentile" | "nlp_percentile";
const COLUMNS: [Key, string][] = [
  ["fusion_percentile", "Fusion"],
  ["financial_percentile", "Financial"],
  ["nlp_percentile", "Text"],
];

interface Props {
  companies: CompanyRow[];
  chosen: string[];
  onToggle: (id: string) => void;
}

/** Every example company ranked, and size against rank. */
export default function RankingView({ companies, chosen, onToggle }: Props) {
  const [by, setBy] = useState<Key>("fusion_percentile");
  const ranked = [...companies].sort((a, b) => (b[by] ?? -1) - (a[by] ?? -1) || a.name.localeCompare(b.name));
  const points = companies
    .filter((c) => c.total_assets !== null && c.fusion_percentile !== null)
    .map((c) => {
      const position = chosen.indexOf(c.id);
      return {
        id: c.id, x: c.total_assets!, y: c.fusion_percentile!, label: shortName(c.name), hollow: !c.real,
        color: position >= 0 ? colorOf(position) : "#7c8aa5", letter: position >= 0 ? letterOf(position) : undefined,
      };
    });
  return (
    <>
      <Card eyebrow="Size effect" title="Size against rank, all examples" subtitle="Filled: real companies. Hollow: fictional. Select a point to add or remove it. Larger companies tend to rank higher, which is much of what the models measure.">
        <ScatterPlot points={points} xLabel="Total assets, US$ m" yLabel="Fusion percentile" xLog yRange={[0, 100]} onSelect={onToggle} />
      </Card>
      <Card testId="ranking" eyebrow="Ranking" title="All example companies" subtitle="Choose a column to rank by. Real and fictional examples are not comparable with each other.">
        <ScrollArea label="Ranking of example companies">
          <table aria-label="Ranking of example companies" className="w-full text-sm">
            <thead className="text-xs text-slate-400">
              <tr className="border-b border-white/10">
                <th className="py-2 pr-3 text-left font-medium">#</th>
                <th className="py-2 pr-3 text-left font-medium">Company</th>
                {COLUMNS.map(([key, label]) => (
                  <th key={key} className="px-2 py-2 text-right font-medium" aria-sort={by === key ? "descending" : undefined}>
                    <button type="button" className="font-medium hover:text-white" onClick={() => setBy(key)}>
                      {label} {by === key ? "↓" : ""}
                    </button>
                  </th>
                ))}
                <th className="px-2 py-2 text-left font-medium">Level</th>
                <th className="py-2 text-right font-medium">Compare</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.07]">
              {ranked.map((c, i) => {
                const on = chosen.includes(c.id);
                return (
                  <tr key={c.id} data-testid="ranking-row">
                    <td className="py-2 pr-3 font-mono text-slate-400">{c[by] === null ? "-" : i + 1}</td>
                    <td className="py-2 pr-3">
                      <Link to={`/companies/${c.id}`} className="inline-block py-1 font-semibold text-white hover:text-glow">
                        {shortName(c.name)}
                      </Link>
                      <span className="block text-xs text-slate-400">{c.real ? `Real, FY${c.fiscal_year}` : "Fictional"}</span>
                    </td>
                    {COLUMNS.map(([key]) => (
                      <td key={key} className="px-2 py-2 text-right font-mono text-slate-200">
                        {c[key] === null ? "-" : fmtPct(c[key])}
                      </td>
                    ))}
                    <td className="px-2 py-2">
                      <RiskBadge level={c.risk_level ?? "Unscored"} />
                    </td>
                    <td className="py-2 text-right">
                      <button
                        type="button"
                        aria-pressed={on}
                        aria-label={`${on ? "Remove" : "Add"} ${shortName(c.name)}`}
                        disabled={c.risk_level === null || (!on && chosen.length >= MAX_COMPANIES)}
                        onClick={() => onToggle(c.id)}
                        className={`rounded-full px-3 py-1 text-xs ring-1 disabled:opacity-40 ${on ? "bg-brand-500/25 text-white ring-glow/50" : "text-slate-200 ring-white/15 hover:bg-white/10"}`}
                      >
                        {on ? "Added" : "Add"}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollArea>
      </Card>
    </>
  );
}
