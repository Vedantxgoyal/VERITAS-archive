import { useState } from "react";
import Card from "@/components/ui/Card";
import type { CompareCompany, Comparison } from "@/lib/types";
import ScatterPlot, { type Point } from "./ScatterPlot";
import { colorOf, Key, letterOf, shortName } from "./series";

const BASIC: { id: string; label: string; of: (c: CompareCompany) => number | null }[] = [
  { id: "assets", label: "Total assets, US$ m", of: (c) => c.total_assets },
  { id: "fusion", label: "Fusion percentile", of: (c) => c.fusion_percentile },
  { id: "financial", label: "Financial percentile", of: (c) => c.financial_percentile },
  { id: "text", label: "MD&A text percentile", of: (c) => c.nlp_percentile },
];

const percentile = (id: string): [number, number] | undefined => (["fusion", "financial", "text"].includes(id) ? [0, 100] : undefined);

export default function ScatterView({ data }: { data: Comparison }) {
  const measures = [...BASIC, ...data.features.filter((f) => f.feature !== "log_at").map((f) => ({ id: f.feature, label: f.label, of: (c: CompareCompany) => c.values[f.feature]?.value ?? null }))];
  const [xId, setX] = useState("assets");
  const [yId, setY] = useState("fusion");
  const xm = measures.find((m) => m.id === xId) ?? measures[0];
  const ym = measures.find((m) => m.id === yId) ?? measures[1];
  const points: Point[] = [];
  const left: string[] = [];
  data.companies.forEach((c, i) => {
    const x = xm.of(c);
    const y = ym.of(c);
    if (x === null || y === null) left.push(shortName(c.name));
    else points.push({ id: c.id, x, y, label: shortName(c.name), color: colorOf(i), letter: letterOf(i) });
  });
  const choose = (label: string, value: string, set: (v: string) => void) => (
    <label className="flex items-center gap-2 text-xs text-slate-300">
      {label}
      <select value={value} onChange={(e) => set(e.target.value)} className="max-w-64 rounded-full border border-white/10 bg-black/40 px-3 py-2 text-sm text-ink">
        {measures.map((m) => (
          <option key={m.id} value={m.id}>
            {m.label}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <Card testId="scatter" eyebrow="Scatter" title="Two measures at once" subtitle="Only the chosen companies. A few points cannot show a relationship; use this to see where they sit.">
      <div className="mb-3 flex flex-wrap gap-4">
        {choose("Across", xm.id, setX)}
        {choose("Up", ym.id, setY)}
      </div>
      <ScatterPlot points={points} xLabel={xm.label} yLabel={ym.label} xLog={xm.id === "assets"} xRange={percentile(xm.id)} yRange={percentile(ym.id)} />
      <ul className="mt-3 flex flex-wrap gap-4 text-xs text-slate-300">
        {data.companies.map((c, i) => (
          <li key={c.id} className="flex items-center gap-2">
            <Key position={i} />
            {shortName(c.name)}
          </li>
        ))}
      </ul>
      {left.length > 0 && <p className="mt-2 text-xs text-amber-200">Not plotted, a value is missing: {left.join(", ")}.</p>}
    </Card>
  );
}
