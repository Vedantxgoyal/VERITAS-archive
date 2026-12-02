import { Link, useSearchParams } from "react-router-dom";
import { fetchCompanies } from "@/api/client";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import RiskBadge from "@/components/ui/RiskBadge";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useRequest } from "@/hooks/useRequest";
import { fmtPct, money } from "@/lib/format";
import type { CompanyRow } from "@/lib/types";
import ScrollArea from "@/components/ui/ScrollArea";
import { PUBLIC_DEMO } from "@/lib/publicDemo";

type SortKey = "name" | "fiscal_year" | "total_assets" | "fusion_percentile";
const COLUMNS: { key: SortKey; label: string; numeric?: boolean }[] = [
  { key: "name", label: "Company" },
  { key: "fiscal_year", label: "Fiscal year", numeric: true },
  { key: "total_assets", label: "Total assets, US$ m", numeric: true },
  { key: "fusion_percentile", label: "Fusion percentile", numeric: true },
];
const FIELD = "rounded-full border border-white/10 bg-black/40 px-4 py-2.5 text-sm text-ink placeholder:text-slate-400";

function compare(a: CompanyRow, b: CompanyRow, key: SortKey, down: boolean): number {
  const x = a[key];
  const y = b[key];
  // companies without a value go last in both directions
  if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
  const order = typeof x === "string" ? x.localeCompare(String(y)) : x - Number(y);
  return down ? -order : order;
}

/** Search, filter and sort the example companies. The choices are kept in the address, so a view can be linked. */
export default function CompanySearch() {
  const { data, error, retry } = useRequest("companies", fetchCompanies);
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const kind = params.get("kind") ?? "all";
  const level = params.get("level") ?? "all";
  const sort = (COLUMNS.find((c) => c.key === params.get("sort"))?.key ?? "name") as SortKey;
  const down = params.get("dir") === "desc";

  const change = (updates: Record<string, string>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(updates)) {
      if (value === "" || value === "all") next.delete(key);
      else next.set(key, value);
    }
    setParams(next, { replace: true });
  };

  if (error) return <ErrorState message={error} onRetry={retry} />;
  if (!data) return <LoadingState message="Loading companies..." />;

  const shown = data.companies
    .filter(
      (c) =>
        c.name.toLowerCase().includes(query.trim().toLowerCase()) &&
        (kind === "all" || c.real === (kind === "real")) &&
        (level === "all" || (c.risk_level ?? "Unscored") === level),
    )
    .sort((a, b) => compare(a, b, sort, down) || a.name.localeCompare(b.name));
  const filtered = query !== "" || kind !== "all" || level !== "all";

  return (
    <Card testId="company-search">
      <div className="flex flex-wrap items-center gap-3">
        <input type="search" aria-label="Search companies by name" placeholder="Search by name" value={query} onChange={(e) => change({ q: e.target.value })} className={`${FIELD} w-full sm:w-72`} />
        <select aria-label="Kind of company" value={kind} onChange={(e) => change({ kind: e.target.value })} className={FIELD}>
          <option value="all">Real and fictional</option>
          {!PUBLIC_DEMO && <option value="real">Real companies</option>}
          <option value="fictional">Fictional examples</option>
        </select>
        <select aria-label="Risk level" value={level} onChange={(e) => change({ level: e.target.value })} className={FIELD}>
          <option value="all">Any level</option>
          <option value="High">High</option>
          <option value="Medium">Medium</option>
          <option value="Low">Low</option>
          <option value="Unscored">Unscored</option>
        </select>
        {filtered && (
          <button type="button" className={buttonClass("quiet", "sm")} onClick={() => change({ q: "", kind: "all", level: "all" })}>
            Clear filters
          </button>
        )}
        <span className="ml-auto text-xs text-slate-400" role="status">
          {shown.length} of {data.companies.length} companies
        </span>
      </div>

      {shown.length === 0 ? (
        <p className="mt-6 text-sm text-slate-300">No company matches. Only the example companies can be searched.</p>
      ) : (
        <ScrollArea label="Example companies" className="mt-4 overflow-x-auto">
          <table aria-label="Example companies" className="w-full text-sm">
            <thead className="text-xs text-slate-400">
              <tr className="border-b border-white/10">
                {COLUMNS.map((c) => (
                  <th key={c.key} aria-sort={sort === c.key ? (down ? "descending" : "ascending") : undefined} className={`py-2 pr-4 font-medium ${c.numeric ? "text-right" : "text-left"}`}>
                    <button
                      type="button"
                      className="py-1 font-medium hover:text-white"
                      // a new column starts ascending for names and descending for numbers
                      onClick={() => change({ sort: c.key, dir: (sort === c.key ? !down : c.numeric) ? "desc" : "" })}
                    >
                      {c.label} {sort === c.key ? (down ? "↓" : "↑") : ""}
                    </button>
                  </th>
                ))}
                <th className="py-2 text-left font-medium">Level</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.07]">
              {shown.map((c) => (
                <tr key={c.id} data-testid="company-row" className="hover:bg-white/[0.04]">
                  <td className="py-2.5 pr-4">
                    <Link to={`/companies/${c.id}`} className="font-semibold text-white hover:text-glow">
                      {c.name.replace(" (synthetic)", "")}
                    </Link>
                    <span className="block text-xs text-slate-400">{c.real ? `Real filing${c.cik ? `, CIK ${c.cik}` : ""}` : "Fictional example"}</span>
                  </td>
                  <td className="py-2.5 pr-4 text-right font-mono text-slate-300">{c.fiscal_year ?? "-"}</td>
                  <td className="py-2.5 pr-4 text-right font-mono text-slate-300">{money(c.total_assets)}</td>
                  <td className="py-2.5 pr-4">
                    {c.fusion_percentile === null ? (
                      <span className="block text-right text-slate-400">-</span>
                    ) : (
                      <span className="flex items-center justify-end gap-3">
                        <span className="hidden h-1.5 w-24 overflow-hidden rounded-full bg-white/10 sm:block" aria-hidden>
                          <span className="block h-full rounded-full bg-glow" style={{ width: `${c.fusion_percentile}%` }} />
                        </span>
                        <span className="w-10 text-right font-mono text-white">{fmtPct(c.fusion_percentile)}</span>
                      </span>
                    )}
                  </td>
                  <td className="py-2.5">
                    <span title={c.unscored_reason ?? undefined}>
                      <RiskBadge level={c.risk_level ?? "Unscored"} />
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      )}
      <p className="mt-4 text-xs leading-relaxed text-slate-400">
        Ticker and industry are not in the research data. The percentile is a rank against training-period filings, not a probability.
      </p>
    </Card>
  );
}
