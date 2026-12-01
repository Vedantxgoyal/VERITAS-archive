import { useState } from "react";
import { fetchProfile } from "@/api/client";
import Card from "@/components/ui/Card";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useRequest } from "@/hooks/useRequest";
import { fmtPct, money } from "@/lib/format";
import type { CompanyProfile, Period, ProfileYear } from "@/lib/types";
import ScrollArea from "@/components/ui/ScrollArea";

export const PERIOD_LABEL: Record<Period, string> = {
  training: "Training", validation: "Validation", test: "Test", late: "Late check", after: "After research", outside: "Outside",
};
const BADGE: Record<string, { label: string; style: string }> = {
  in_sample: { label: "In-sample", style: "bg-amber-400/15 text-amber-200 ring-amber-400/40" },
  unused: { label: "Unused year", style: "bg-brand-500/15 text-brand-200 ring-brand-500/40" },
  withheld: { label: "Withheld", style: "bg-white/5 text-slate-300 ring-white/15" },
};
const NONE = { label: "No score", style: "bg-white/5 text-slate-300 ring-white/15" };
const badgeOf = (y: ProfileYear) => BADGE[y.status] ?? NONE;

const W = 760;
const H = 272;
const M = { l: 40, r: 12, t: 38, b: 52 };

/**
 * One mark per year that has a score. Marks are never joined, and a year without a score gets a mark below
 * the axis, not a zero.
 */
function Chart({ years, selected, onSelect }: { years: ProfileYear[]; selected: number | null; onSelect: (year: number) => void }) {
  const first = years[0].fiscal_year;
  const span = years[years.length - 1].fiscal_year - first + 1;
  const step = (W - M.l - M.r) / span;
  const x = (year: number) => M.l + (year - first + 0.5) * step;
  const y = (pct: number) => M.t + (1 - pct / 100) * (H - M.t - M.b);
  // consecutive years of the same research period share one band
  const bands: { period: Period; from: number; to: number }[] = [];
  for (const row of years) {
    const last = bands[bands.length - 1];
    if (last?.period === row.period) last.to = row.fiscal_year;
    else bands.push({ period: row.period, from: row.fiscal_year, to: row.fiscal_year });
  }
  return (
    <ScrollArea label="Rank by year, chart">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[34rem]" role="group" aria-label="Fusion percentile by fiscal year">
        {bands.map((b, i) => (
          <g key={b.period}>
            <rect x={x(b.from) - step / 2} y={M.t - 30} width={(b.to - b.from + 1) * step} height={H - M.b - M.t + 30} fill="#ffffff" opacity={i % 2 ? 0.05 : 0.02} />
            <text x={(x(b.from) + x(b.to)) / 2} y={M.t - 18} fontSize="10" fill="#cbd5e1" textAnchor="middle">
              {PERIOD_LABEL[b.period]}
            </text>
          </g>
        ))}
        {[0, 50, 80, 95].map((t) => (
          <g key={t}>
            <line x1={M.l} x2={W - M.r} y1={y(t)} y2={y(t)} stroke="rgba(255,255,255,0.1)" strokeDasharray={t >= 80 ? "4 4" : undefined} />
            <text x={M.l - 6} y={y(t) + 3} fontSize="10" fill="#94a3b8" textAnchor="end">{t}</text>
          </g>
        ))}
        {years.map((row) => {
          const label = row.score ? `FY${row.fiscal_year}: percentile ${fmtPct(row.score.fusion_percentile)}, ${badgeOf(row).label}` : `FY${row.fiscal_year}: ${badgeOf(row).label}, no score`;
          const cx = x(row.fiscal_year);
          const cy = row.score ? y(row.score.fusion_percentile) : H - M.b + 12;
          return (
            <g key={row.fiscal_year} role="button" tabIndex={0} aria-label={label} aria-pressed={selected === row.fiscal_year} className="cursor-pointer" onClick={() => onSelect(row.fiscal_year)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  onSelect(row.fiscal_year);
                }
              }}>
              <title>{label}</title>
              <rect x={cx - step / 2} y={M.t} width={step} height={H - M.t - M.b + 22} fill="transparent" />
              {row.score ? (
                // hollow amber: used to fit the model; filled cyan: not used
                <circle cx={cx} cy={cy} r={selected === row.fiscal_year ? 7 : 5} fill={row.status === "in_sample" ? "#080a0f" : "#00d4ff"} stroke={row.status === "in_sample" ? "#fcd34d" : "#00d4ff"} strokeWidth="2" />
              ) : (
                <path d={`M ${cx - 4} ${cy - 4} l 8 8 M ${cx + 4} ${cy - 4} l -8 8`} stroke={selected === row.fiscal_year ? "#ffffff" : "#64748b"} strokeWidth="1.6" />
              )}
              <text x={cx} y={H - 12} fontSize="9" fill="#94a3b8" textAnchor="end" transform={`rotate(-50 ${cx} ${H - 12})`}>{row.fiscal_year}</text>
            </g>
          );
        })}
      </svg>
    </ScrollArea>
  );
}

function History({ profile }: { profile: CompanyProfile }) {
  const [selected, setSelected] = useState<number | null>(null);
  const chosen = profile.years.find((y) => y.fiscal_year === selected);
  const notes = new Map(profile.years.map((y) => [y.status, y]));
  if (profile.years.length === 0) return <Card title="No years" subtitle="The profile holds no years for this company." />;
  return (
    <>
      {!profile.scores_current && (
        <p className="rounded-xl bg-amber-500/10 p-4 text-sm text-amber-200 ring-1 ring-amber-400/30">
          The saved scores were made by a different model, so they are hidden. Run ml/serving/make_profiles.py again.
        </p>
      )}
      <Card testId="history-chart" eyebrow="History" title="Rank by year" subtitle="Hollow amber: a year used to fit the model. Filled cyan: a year it never used. A cross: no score. Select a year for details.">
        <Chart years={profile.years} selected={selected} onSelect={setSelected} />
        <div className="mt-3 text-sm text-slate-300" aria-live="polite">
          {chosen ? (
            <p>
              <strong className="text-white">FY{chosen.fiscal_year}</strong> ({PERIOD_LABEL[chosen.period].toLowerCase()} period).{" "}
              {chosen.score
                ? `Fusion percentile ${fmtPct(chosen.score.fusion_percentile)} (${chosen.score.risk_level}); financial ${fmtPct(chosen.score.financial_percentile)}, text ${fmtPct(chosen.score.nlp_percentile)}. `
                : "No score. "}
              {chosen.note}
            </p>
          ) : (
            <p className="text-slate-400">Years missing from the chart are not in the dataset.</p>
          )}
        </div>
      </Card>
      <Card testId="profile" eyebrow={profile.name} title="Year by year" subtitle="Figures in US$ millions, as supplied in the research dataset. The score is a percentile rank, not a probability and not a finding of fraud.">
        <ScrollArea label="Company figures year by year">
          <table aria-label="Company figures year by year" className="w-full text-sm text-slate-300">
            <thead className="text-left text-xs text-slate-400">
              <tr>
                <th className="py-1">Fiscal year</th>
                <th className="py-1">Period</th>
                <th className="py-1 pr-3 text-right">Total assets</th>
                <th className="py-1 pr-3 text-right">Sales</th>
                <th className="py-1 pr-3 text-right">Net income</th>
                <th className="py-1">Kind of year</th>
                <th className="py-1 text-right">Fusion percentile</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/10">
              {profile.years.map((row) => (
                <tr key={row.fiscal_year} data-testid={`year-${row.fiscal_year}`} className={row.status === "in_sample" ? "bg-amber-400/[0.04]" : undefined}>
                  <td className="py-2 pr-3 font-mono text-slate-200">{row.fiscal_year}</td>
                  <td className="py-2 pr-3 text-xs">{PERIOD_LABEL[row.period]}</td>
                  <td className="py-2 pr-3 text-right font-mono">{money(row.facts.total_assets)}</td>
                  <td className="py-2 pr-3 text-right font-mono">{money(row.facts.sales)}</td>
                  <td className="py-2 pr-3 text-right font-mono">{money(row.facts.net_income)}</td>
                  <td className="py-2 pr-3">
                    <span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs ring-1 ${badgeOf(row).style}`} title={row.note}>
                      {badgeOf(row).label}
                    </span>
                  </td>
                  <td className="py-2 text-right">
                    {row.score ? (
                      <span className={`font-mono ${row.status === "in_sample" ? "italic text-amber-100/80" : "text-white"}`}>
                        {fmtPct(row.score.fusion_percentile)} ({row.score.risk_level})
                      </span>
                    ) : (
                      <span className="text-slate-400">-</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
        <dl className="mt-4 space-y-1 text-xs text-slate-400">
          {[...notes.values()].map((row) => (
            <div key={row.status}>
              <dt className="inline font-semibold text-slate-300">{badgeOf(row).label}: </dt>
              <dd className="inline">{row.note}</dd>
            </div>
          ))}
        </dl>
      </Card>
    </>
  );
}

/** Multi-year view. Which years carry a score is decided by the server. */
export default function HistoryTab({ id, real }: { id: string; real: boolean }) {
  if (!real) return <Card title="No history" subtitle="Fictional examples have one made-up year. Multi-year profiles exist only for the real example companies." />;
  return <Loaded id={id} />;
}

function Loaded({ id }: { id: string }) {
  const { data, error, retry } = useRequest(`profile:${id}`, () => fetchProfile(id));
  if (error) return <ErrorState message={error} onRetry={retry} />;
  if (!data) return <LoadingState message="Loading the history..." />;
  return <History profile={data} />;
}
