import { fmtPct } from "@/lib/format";
import type { PredictResponse } from "@/lib/types";
import { Card } from "./ResultsDashboard";

export interface CompareRow {
  id: string;
  name: string;
  result: PredictResponse;
  real?: boolean;
}

const LEVEL: Record<string, string> = {
  Low: "bg-emerald-500/10 text-emerald-300 ring-emerald-500/30",
  Medium: "bg-amber-500/10 text-amber-300 ring-amber-500/30",
  High: "bg-red-500/10 text-red-300 ring-red-500/30",
};

export default function CompareTable({ rows, onSelect }: { rows: CompareRow[]; onSelect: (id: string) => void }) {
  const sorted = [...rows].sort((a, b) => b.result.fusion_percentile - a.result.fusion_percentile);
  return (
    <Card title="All example companies, ranked by fusion percentile" subtitle="Every row is a live model prediction. Real companies are ranked mostly by size. Click a row to inspect it." testId="compare">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
              <th className="py-2 pr-3 font-medium">Company</th>
              <th className="px-3 py-2 font-medium">Fusion</th>
              <th className="px-3 py-2 text-right font-medium">Financial</th>
              <th className="px-3 py-2 text-right font-medium">NLP</th>
              <th className="px-3 py-2 font-medium">Level</th>
              <th className="px-3 py-2 font-medium">Models</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((row) => (
              <tr key={row.id} className="cursor-pointer border-b border-slate-800 hover:bg-slate-800" onClick={() => onSelect(row.id)}>
                <td className="py-2 pr-3 font-medium text-slate-200">{row.name.replace(" (synthetic)", "")}</td>
                <td className="px-3 py-2">
                  <div className="flex items-center gap-2">
                    <div className="h-2 w-28 overflow-hidden rounded-full bg-slate-700">
                      <div className="h-full rounded-full bg-indigo-600" style={{ width: `${row.result.fusion_percentile}%` }} />
                    </div>
                    <span className="w-9 tabular-nums">{fmtPct(row.result.fusion_percentile)}</span>
                  </div>
                </td>
                <td className="px-3 py-2 text-right tabular-nums">{fmtPct(row.result.financial_percentile)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{fmtPct(row.result.nlp_percentile)}</td>
                <td className="px-3 py-2">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${LEVEL[row.result.risk_level]}`}>{row.result.risk_level}</span>
                </td>
                <td className="px-3 py-2 text-xs text-slate-400">{row.result.model_agreement.label}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-slate-400">
        Note how firm size drives much of the ordering: this is the main signal the research found, and it is why the models discriminate only weakly.
      </p>
    </Card>
  );
}
