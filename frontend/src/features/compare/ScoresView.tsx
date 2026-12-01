import { Link } from "react-router-dom";
import Card from "@/components/ui/Card";
import RiskBadge from "@/components/ui/RiskBadge";
import { fmtPct, money } from "@/lib/format";
import type { CompareCompany } from "@/lib/types";
import { colorOf, Key, shortName } from "./series";
import ScrollArea from "@/components/ui/ScrollArea";

const SCORES = [
  ["fusion_percentile", "Fusion, numbers and text (stacked logistic regression)"],
  ["financial_percentile", "Financial (logistic regression)"],
  ["nlp_percentile", "MD&A text (TF-IDF + logistic regression)"],
] as const;

export default function ScoresView({ companies }: { companies: CompareCompany[] }) {
  const largest = Math.max(1, ...companies.map((c) => c.total_assets ?? 0));
  return (
    <>
      <Card testId="scores" eyebrow="Rank" title="Percentiles side by side" subtitle="Position among firm-years from the training period. Not probabilities.">
        <div className="space-y-6">
          {SCORES.map(([key, label]) => (
            <div key={key} role="group" aria-label={label}>
              <p className="mb-2 text-sm font-semibold text-white">{label}</p>
              <ul className="space-y-2">
                {companies.map((c, i) => (
                  <li key={c.id} className="flex items-center gap-3">
                    <Key position={i} />
                    <span className="w-28 truncate text-xs text-slate-300 sm:w-48">{shortName(c.name)}</span>
                    <span className="h-2 flex-1 overflow-hidden rounded-full bg-white/10" aria-hidden>
                      <span className="block h-full rounded-full" style={{ width: `${c[key] ?? 0}%`, background: colorOf(i) }} />
                    </span>
                    <span className="w-12 text-right font-mono text-sm text-white">{c[key] === null ? "-" : fmtPct(c[key])}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </Card>

      <Card eyebrow="Profile" title="Size and level">
        <ScrollArea label="Size and level of the chosen companies">
          <table aria-label="Size and level of the chosen companies" className="w-full text-sm">
            <thead className="text-left text-xs text-slate-400">
              <tr>
                <th className="py-1 pr-3 font-medium">Company</th>
                <th className="py-1 pr-3 font-medium">Level</th>
                <th className="py-1 pr-3 text-right font-medium">Total assets, US$ m</th>
                <th className="w-1/3 py-1 font-medium">Relative size</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/10">
              {companies.map((c, i) => (
                <tr key={c.id}>
                  <td className="py-2 pr-3">
                    <Link to={`/companies/${c.id}`} className="flex items-center gap-2 py-1 font-semibold text-white hover:text-glow">
                      <Key position={i} />
                      {shortName(c.name)}
                    </Link>
                  </td>
                  <td className="py-2 pr-3">
                    <RiskBadge level={c.risk_level ?? "Unscored"} />
                  </td>
                  <td className="py-2 pr-3 text-right font-mono">{money(c.total_assets)}</td>
                  <td className="py-2">
                    <span className="block h-1.5 rounded-full" style={{ width: `${((c.total_assets ?? 0) / largest) * 100}%`, minWidth: 2, background: colorOf(i) }} aria-hidden />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      </Card>
    </>
  );
}
