import { useEffect, useState } from "react";
import { fetchProfile, fetchProfiles, messageOf } from "@/api/client";
import { fmtPct } from "@/lib/format";
import type { CompanyProfile, ProfileList, ProfileYear } from "@/lib/types";
import { Card } from "./ResultsDashboard";

const money = (v: number | null) => (v === null ? "-" : Math.round(v).toLocaleString("en-US"));

const BADGE: Record<string, { label: string; style: string }> = {
  in_sample: { label: "In-sample", style: "bg-amber-400/15 text-amber-200 ring-amber-400/40" },
  unused: { label: "Unused year", style: "bg-sky-400/15 text-sky-200 ring-sky-400/40" },
  withheld: { label: "Withheld", style: "bg-white/5 text-slate-400 ring-white/15" },
};
const NONE = { label: "No score", style: "bg-white/5 text-slate-400 ring-white/15" };

function Row({ year }: { year: ProfileYear }) {
  const badge = BADGE[year.status] ?? NONE;
  const s = year.score;
  return (
    <tr data-testid={`year-${year.fiscal_year}`} className={year.status === "in_sample" ? "bg-amber-400/[0.04]" : undefined}>
      <td className="py-2 pr-3 font-mono text-slate-200">{year.fiscal_year}</td>
      <td className="py-2 pr-3 text-right font-mono">{money(year.facts.total_assets)}</td>
      <td className="py-2 pr-3 text-right font-mono">{money(year.facts.sales)}</td>
      <td className="py-2 pr-3 text-right font-mono">{money(year.facts.net_income)}</td>
      <td className="py-2 pr-3">
        <span className={`inline-block whitespace-nowrap rounded-full px-2 py-0.5 text-xs ring-1 ${badge.style}`} title={year.note}>
          {badge.label}
        </span>
      </td>
      <td className="py-2 text-right">
        {s ? (
          <span className={`font-mono ${year.status === "in_sample" ? "italic text-amber-100/80" : "text-white"}`}>
            {fmtPct(s.fusion_percentile)} ({s.risk_level})
          </span>
        ) : (
          <span className="text-slate-500">-</span>
        )}
      </td>
    </tr>
  );
}

/** Multi-year view of the real example companies. Which years carry a score is decided by the server. */
export default function CompanyProfiles() {
  const [list, setList] = useState<ProfileList["companies"] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchProfiles()
      .then((d) => (setList(d.companies), setSelected(d.companies[0]?.id ?? null)))
      .catch((e) => setError(messageOf(e)));
  }, []);

  useEffect(() => {
    if (!selected) return;
    let current = true;
    setProfile(null);
    fetchProfile(selected)
      .then((p) => current && setProfile(p))
      .catch((e) => current && setError(messageOf(e)));
    return () => {
      current = false;
    };
  }, [selected]);

  if (error)
    return (
      <div role="alert" className="rounded-2xl border border-red-400/40 bg-red-500/10 p-4 text-sm text-red-200">
        {error}
      </div>
    );
  if (!list) return <p className="text-sm text-slate-400">Loading companies...</p>;

  const notes = new Map((profile?.years ?? []).map((y) => [(BADGE[y.status] ?? NONE).label + y.note, y]));
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-2">
        {list.map((c) => (
          <button
            key={c.id}
            type="button"
            aria-pressed={c.id === selected}
            onClick={() => setSelected(c.id)}
            className={`rounded-xl px-3 py-2 text-sm ring-1 transition ${
              c.id === selected ? "bg-indigo-500/25 text-white ring-indigo-400/50" : "text-slate-300 ring-white/10 hover:bg-white/5"
            }`}
          >
            {c.name}
          </button>
        ))}
      </div>
      {!profile ? (
        <p className="text-sm text-slate-400">Loading profile...</p>
      ) : (
        <Card
          testId="profile"
          eyebrow={profile.name}
          title="Year by year"
          subtitle="Figures in US$ millions, as supplied in the research dataset. The score is a percentile rank against training-period filings, not a probability and not a finding of fraud. Missing years are not in the dataset."
        >
          {!profile.scores_current && (
            <p className="mb-3 text-sm text-amber-200">
              The saved scores were made by a different model, so they are hidden. Run ml/serving/make_profiles.py again.
            </p>
          )}
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-slate-300">
              <thead className="text-left text-xs text-slate-500">
                <tr>
                  <th className="py-1">Fiscal year</th>
                  <th className="py-1 pr-3 text-right">Total assets</th>
                  <th className="py-1 pr-3 text-right">Sales</th>
                  <th className="py-1 pr-3 text-right">Net income</th>
                  <th className="py-1">Kind of year</th>
                  <th className="py-1 text-right">Fusion percentile</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/10">
                {profile.years.map((y) => (
                  <Row key={y.fiscal_year} year={y} />
                ))}
              </tbody>
            </table>
          </div>
          <dl className="mt-4 space-y-1 text-xs text-slate-400">
            {[...notes.values()].map((y) => (
              <div key={y.status}>
                <dt className="inline font-semibold text-slate-300">{(BADGE[y.status] ?? NONE).label}: </dt>
                <dd className="inline">{y.note}</dd>
              </div>
            ))}
          </dl>
        </Card>
      )}
    </div>
  );
}
