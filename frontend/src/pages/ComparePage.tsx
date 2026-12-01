import { useSearchParams } from "react-router-dom";
import { fetchCompanies, fetchComparison } from "@/api/client";
import Card from "@/components/ui/Card";
import PageHeader from "@/components/ui/PageHeader";
import { ErrorState, LoadingState } from "@/components/ui/States";
import Tabs from "@/components/ui/Tabs";
import CompanyPicker from "@/features/compare/CompanyPicker";
import HistoryView from "@/features/compare/HistoryView";
import PeerMethod from "@/features/compare/PeerMethod";
import RankingView from "@/features/compare/RankingView";
import RatiosView from "@/features/compare/RatiosView";
import ScatterView from "@/features/compare/ScatterView";
import ScoresView from "@/features/compare/ScoresView";
import { MAX_COMPANIES } from "@/features/compare/series";
import { useRequest } from "@/hooks/useRequest";

type Tab = "scores" | "ratios" | "history" | "scatter" | "ranking";
const TABS: [Tab, string][] = [["scores", "Scores"], ["ratios", "Ratios"], ["history", "History"], ["scatter", "Scatter"], ["ranking", "All companies"]];

function Chosen({ ids, tab }: { ids: string[]; tab: Exclude<Tab, "ranking"> }) {
  const { data, error, retry } = useRequest(`compare:${ids.join(",")}`, () => fetchComparison(ids));
  if (error) return <ErrorState message={error} onRetry={retry} />;
  if (!data) return <LoadingState message="Comparing..." />;
  return (
    <>
      {tab === "scores" && <ScoresView companies={data.companies} />}
      {tab === "ratios" && <RatiosView data={data} />}
      {tab === "history" && <HistoryView companies={data.companies} />}
      {tab === "scatter" && <ScatterView data={data} />}
      <PeerMethod data={data} />
    </>
  );
}

export default function ComparePage() {
  const companies = useRequest("companies", fetchCompanies);
  const [params, setParams] = useSearchParams();
  const ids = [...new Set((params.get("ids") ?? "").split(",").filter(Boolean))].slice(0, MAX_COMPANIES);
  const tab = TABS.find(([t]) => t === params.get("tab"))?.[0] ?? (ids.length >= 2 ? "scores" : "ranking");

  const update = (nextIds: string[], nextTab: Tab | null = (params.get("tab") as Tab | null) ?? null) => {
    const next: Record<string, string> = {};
    if (nextIds.length) next.ids = nextIds.join(",");
    if (nextTab) next.tab = nextTab;
    setParams(next, { replace: true });
  };
  // adding from the ranking list keeps the reader on that list
  const toggle = (id: string) => update(ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id].slice(0, MAX_COMPANIES), "ranking");

  return (
    <>
      <PageHeader eyebrow="Compare companies" light="Side by" strong="side." subtitle="Choose two to six companies to compare their ranks, financial measures against peers, and history." />
      {companies.error ? (
        <ErrorState message={companies.error} onRetry={companies.retry} />
      ) : !companies.data ? (
        <LoadingState message="Loading companies..." />
      ) : (
        <>
          <CompanyPicker companies={companies.data.companies} chosen={ids} onChange={(next) => update(next)} />
          <Tabs label="Comparison views" panelId="compare-panel" tabs={TABS} value={tab} onChange={(next) => update(ids, next)} />
          <div id="compare-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="space-y-6">
            {tab === "ranking" ? (
              <RankingView companies={companies.data.companies} chosen={ids} onToggle={toggle} />
            ) : ids.length < 2 ? (
              <Card title="Choose at least two companies" subtitle="Add them with the box above, or from the All companies tab." />
            ) : (
              <Chosen ids={ids} tab={tab} />
            )}
          </div>
        </>
      )}
    </>
  );
}
