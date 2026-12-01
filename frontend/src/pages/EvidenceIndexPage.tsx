import { useState } from "react";
import { Link } from "react-router-dom";
import { fetchCompanies } from "@/api/client";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import PageHeader from "@/components/ui/PageHeader";
import RiskBadge from "@/components/ui/RiskBadge";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useRequest } from "@/hooks/useRequest";
import { useAnalysis } from "@/state/analysis";

/** Choose whose filing text to examine. */
export default function EvidenceIndexPage() {
  const { data, error, retry } = useRequest("companies", fetchCompanies);
  const { analysed, active } = useAnalysis();
  const [query, setQuery] = useState("");
  const shown = data?.companies.filter((c) => c.name.toLowerCase().includes(query.trim().toLowerCase())) ?? [];
  return (
    <>
      <PageHeader eyebrow="Evidence explorer" light="Read the" strong="evidence." subtitle="Open a filing's text, see where the wording that moved the text score sits, search it, and copy exact citations." />
      {analysed && (
        <Card title="Your current analysis" subtitle={active ? active.name : "The figures and text you entered on the Analyze page."}>
          <Link to="/evidence/current" className={buttonClass()}>
            Explore the current analysis
          </Link>
        </Card>
      )}
      {error ? (
        <ErrorState message={error} onRetry={retry} />
      ) : !data ? (
        <LoadingState message="Loading companies..." />
      ) : (
        <Card title="Example companies">
          <input
            type="search"
            aria-label="Search companies by name"
            placeholder="Search by name"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="my-3 w-full max-w-sm rounded-full border border-white/10 bg-black/40 px-5 py-2.5 text-sm text-ink placeholder:text-slate-400"
          />
          {shown.length === 0 && <p className="text-sm text-slate-300">No company matches.</p>}
          <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {shown.map((c) => (
              <li key={c.id}>
                {c.risk_level === null ? (
                  <span className="glass-tile block p-3 text-sm text-slate-400">
                    {c.name.replace(" (synthetic)", "")}: {c.unscored_reason}
                  </span>
                ) : (
                  <Link to={`/companies/${c.id}/evidence`} className="glass-tile flex items-center justify-between gap-3 p-3 hover:border-glow/40">
                    <span>
                      <span className="block text-sm font-semibold text-white">{c.name.replace(" (synthetic)", "")}</span>
                      <span className="block text-xs text-slate-400">{c.real ? `Real filing, FY${c.fiscal_year}` : "Fictional example"}</span>
                    </span>
                    <RiskBadge level={c.risk_level} />
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
