import { useEffect, useState } from "react";
import { fetchProfile, fetchProfiles, messageOf } from "@/api/client";
import { fmtPct } from "@/lib/format";
import type { CompanyProfile, ProfileList, ProfileYear } from "@/lib/types";
import Card from "./ui/Card";
import { ErrorState, LoadingState } from "./ui/States";

const money = (v: number | null) => (v === null ? "-" : Math.round(v).toLocaleString("en-US"));

const BADGE: Record<string, { label: string; style: string }> = {
  in_sample: { label: "In-sample", style: "bg-amber-400/15 text-amber-200 ring-amber-400/40" },
  unused: { label: "Unused year", style: "bg-brand-500/15 text-brand-200 ring-brand-500/40" },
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
          <span className="text-slate-400">-</span>
        )}
      </td>
    </tr>
  );
}

/** Multi-year view of the real example companies. Which years carry a score is decided by the server. */
export default function CompanyProfiles({ selected: chosen, onSelect }: { selected: string | null; onSelect: (id: string) => void }) {
  const [list, setList] = useState<ProfileList["companies"] | null>(null);
  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState("");
  const selected = chosen ?? list?.[0]?.id ?? null;

  useEffect(() => {
    setListError(null);
    fetchProfiles()
      .then((d) => setList(d.companies))
      .catch((e) => setListError(messageOf(e)));
  }, [attempt]);

  useEffect(() => {
    if (!selected) return;
    let current = true;
    setProfile(null);
    setProfileError(null);
    fetchProfile(selected)
      .then((p) => current && setProfile(p))
      .catch((e) => current && setProfileError(messageOf(e)));
    return () => {
      current = false;
    };
  }, [selected, attempt]);

  if (listError) return <ErrorState message={listError} onRetry={() => setAttempt((n) => n + 1)} />;
  if (!list) return <LoadingState message="Loading companies..." />;
  const shown = list.filter((c) => c.name.toLowerCase().includes(query.trim().toLowerCase()));

  const notes = new Map((profile?.years ?? []).map((y) => [(BADGE[y.status] ?? NONE).label + y.note, y]));
  return (
    <div className="space-y-6">
      <input
        type="search"
        aria-label="Search companies by name"
        placeholder="Search companies by name"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="w-full max-w-sm rounded-full border border-white/10 bg-black/40 px-5 py-2.5 text-sm text-ink placeholder:text-slate-400"
      />
      <div className="flex flex-wrap gap-2">
        {shown.length === 0 && <p className="text-sm text-slate-400">No company name contains "{query.trim()}". Only the real example companies have profiles.</p>}
        {shown.map((c) => (
          <button
            key={c.id}
            type="button"
            aria-pressed={c.id === selected}
            onClick={() => onSelect(c.id)}
            className={`rounded-xl px-3 py-2 text-sm ring-1 transition ${
              c.id === selected ? "bg-brand-500/25 text-white ring-brand-400/50" : "text-slate-300 ring-white/10 hover:bg-white/5"
            }`}
          >
            {c.name}
          </button>
        ))}
      </div>
      {profileError ? (
        <ErrorState message={profileError} onRetry={() => setAttempt((n) => n + 1)} />
      ) : !profile ? (
        <LoadingState message="Loading profile..." />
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
              <thead className="text-left text-xs text-slate-400">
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
