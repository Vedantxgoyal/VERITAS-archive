import { Link } from "react-router-dom";
import { fetchOverview } from "@/api/client";
import { STATUS_LABEL } from "@/components/CasesPage";
import Card from "@/components/ui/Card";
import RiskBadge from "@/components/ui/RiskBadge";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useRequest } from "@/hooks/useRequest";
import { fmtPct, when } from "@/lib/format";
import type { LevelCounts, Overview } from "@/lib/types";
import ScrollArea from "@/components/ui/ScrollArea";
import { PUBLIC_DEMO } from "@/lib/publicDemo";

const BAR = { Low: "bg-emerald-400", Medium: "bg-amber-400", High: "bg-red-400", Unscored: "bg-slate-500" };
const LEVELS = ["Low", "Medium", "High", "Unscored"] as const;

function Metric({ label, value, note, to }: { label: string; value: string; note: string; to: string }) {
  return (
    <Link to={to} className="glass block p-5 transition hover:-translate-y-0.5 hover:border-glow/40">
      <span className="block text-xs font-semibold uppercase tracking-[0.14em] text-slate-300">{label}</span>
      <span className="mt-2 block text-4xl font-light text-white">{value}</span>
      <span className="mt-1 block text-xs leading-relaxed text-slate-400">{note}</span>
    </Link>
  );
}

/** One kind of example as a bar split by risk level. Each level opens the matching company list. */
function Distribution({ kind, title, counts }: { kind: "real" | "fictional"; title: string; counts: LevelCounts }) {
  const total = LEVELS.reduce((sum, level) => sum + counts[level], 0);
  if (total === 0) return <p className="text-sm text-slate-400">{title}: none on this computer.</p>;
  const shown = LEVELS.filter((level) => level !== "Unscored" || counts[level] > 0);
  return (
    <div role="group" aria-label={`${title} by risk level`}>
      <p className="mb-2 text-sm font-semibold text-white">
        {title} <span className="font-normal text-slate-400">({total})</span>
      </p>
      <div className="flex h-3 overflow-hidden rounded-full bg-white/10" aria-hidden>
        {shown.map((level) => (
          <span key={level} className={BAR[level]} style={{ width: `${(counts[level] / total) * 100}%` }} />
        ))}
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        {shown.map((level) => (
          <Link
            key={level}
            to={`/companies?kind=${kind}&level=${level}`}
            className="flex items-center gap-2 rounded-full px-3 py-1.5 text-xs text-slate-200 ring-1 ring-white/15 hover:bg-white/10"
          >
            <span className={`h-2 w-2 rounded-full ${BAR[level]}`} aria-hidden />
            {level} {counts[level]}
          </Link>
        ))}
      </div>
    </div>
  );
}

function Recent({ cases }: { cases: Overview["cases"]["recent"] }) {
  if (cases.length === 0)
    return (
      <p className="text-sm text-slate-300">
        No investigations saved yet.{" "}
        <Link to="/analyze" className="text-glow underline underline-offset-2">
          Analyze a filing
        </Link>{" "}
        and save it to start one.
      </p>
    );
  return (
    <ScrollArea label="Recent investigations">
      <table aria-label="Recent investigations" className="w-full text-sm">
        <thead className="text-left text-xs text-slate-400">
          <tr>
            <th className="py-1 pr-3 font-medium">Company</th>
            <th className="py-1 pr-3 font-medium">Fiscal year</th>
            <th className="py-1 pr-3 font-medium">Level</th>
            <th className="py-1 pr-3 text-right font-medium">Percentile</th>
            <th className="py-1 pr-3 font-medium">Status</th>
            <th className="py-1 font-medium">Updated</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-white/10">
          {cases.map((c) => (
            <tr key={c.id}>
              <td className="py-2 pr-3">
                <Link to={`/cases/${c.id}`} className="font-semibold text-white hover:text-glow">
                  {c.title}
                </Link>
                {c.title !== c.company && <span className="block text-xs text-slate-400">{c.company}</span>}
              </td>
              <td className="py-2 pr-3 text-slate-300">{c.fiscal_year ?? "unknown"}</td>
              <td className="py-2 pr-3">
                <RiskBadge level={c.risk_level} />
              </td>
              <td className="py-2 pr-3 text-right font-mono">{fmtPct(c.fusion_percentile)}</td>
              <td className="py-2 pr-3 text-slate-300">{STATUS_LABEL[c.status]}</td>
              <td className="whitespace-nowrap py-2 text-xs text-slate-400">{when(c.updated_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollArea>
  );
}

export default function OverviewFigures() {
  const { data, error, retry } = useRequest("overview", fetchOverview);
  if (error) return <ErrorState message={error} onRetry={retry} />;
  if (!data) return <LoadingState message="Loading the figures..." />;
  const { companies, profiles, cases, model, distribution } = data;
  return (
    <div className="space-y-6" data-testid="overview-figures">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Metric label="Example companies" value={String(companies.total)} note={`${companies.real} real, ${companies.fictional} fictional`} to="/companies" />
        {PUBLIC_DEMO ? null : profiles.available ? (
          <Metric
            label="Company-years scored"
            value={String(profiles.scores_current ? profiles.scored : 0)}
            note={`of ${profiles.firm_years} in the profiles; ${profiles.withheld} research test years withheld`}
            to="/companies?kind=real"
          />
        ) : (
          <Metric label="Company-years scored" value="-" note="Company profiles are not built on this computer" to="/companies" />
        )}
        {!PUBLIC_DEMO && (
          <>
        <Metric label="Open investigations" value={String(cases.open + cases.in_review)} note={`${cases.in_review} in review, ${cases.closed} closed`} to="/cases" />
        <Metric label="High-ranked, not closed" value={String(cases.high_active)} note="saved cases ranked High" to="/cases" />
          </>
        )}
        <Metric label="Model" value={model.loaded ? "Ready" : "Down"} note={model.version ?? "not loaded"} to="/system" />
      </div>

      <Card eyebrow="Distribution" title="Where the examples rank" subtitle="Choose a level to see those companies. These are the example companies only, not a market-wide picture.">
        {distribution ? (
          <div className="grid gap-6 md:grid-cols-2">
            {!PUBLIC_DEMO && <Distribution kind="real" title="Real companies" counts={distribution.real} />}
            <Distribution kind="fictional" title="Fictional examples" counts={distribution.fictional} />
          </div>
        ) : (
          <p className="text-sm text-slate-300">No levels: the model is not loaded.</p>
        )}
        <p className="mt-4 text-xs text-slate-400">
          {PUBLIC_DEMO ? "Every example here is fictional." : "Real companies rank high mainly because they are large and their filings are long. Real and fictional examples are not comparable with each other."}
        </p>
      </Card>

      {!PUBLIC_DEMO && (
      <Card eyebrow="Activity" title="Recent investigations" subtitle="Your saved cases, last changed first. Analyses you did not save are not recorded.">
        <Recent cases={cases.recent} />
      </Card>
      )}
    </div>
  );
}
