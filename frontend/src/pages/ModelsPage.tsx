import { Link, useSearchParams } from "react-router-dom";
import { fetchModels } from "@/api/client";
import EvidencePanel from "@/components/EvidencePanel";
import { buttonClass } from "@/components/ui/button";
import PageHeader from "@/components/ui/PageHeader";
import { ErrorState, LoadingState } from "@/components/ui/States";
import Tabs from "@/components/ui/Tabs";
import Compared from "@/features/research/Compared";
import Method from "@/features/research/Method";
import Performance, { SPLIT_TABS, type SplitTab } from "@/features/research/Performance";
import { useRequest } from "@/hooks/useRequest";

type Tab = "performance" | "compared" | "calibration" | "method";
const TABS: [Tab, string][] = [["performance", "Performance"], ["compared", "Models compared"], ["calibration", "Calibration and errors"], ["method", "Method and limitations"]];

function Saved({ tab, population, split, onChange }: { tab: Exclude<Tab, "calibration">; population: string; split: SplitTab; onChange: (population: string, split: SplitTab) => void }) {
  const { data, error, retry } = useRequest("models", fetchModels);
  if (error) return <ErrorState message={error} onRetry={retry} />;
  if (!data) return <LoadingState message="Loading the saved results..." />;
  return (
    <>
      {data.unavailable.length > 0 && (
        <p role="note" className="rounded-xl bg-amber-500/10 p-4 text-sm text-amber-200 ring-1 ring-amber-400/30">
          Some saved result files could not be read, so parts are missing: {data.unavailable.join(", ")}.
        </p>
      )}
      {tab === "method" ? (
        <Method data={data} />
      ) : tab === "compared" ? (
        <Compared groups={data.compared} />
      ) : (
        <Performance data={data} population={population} split={split} onChange={onChange} />
      )}
    </>
  );
}

export default function ModelsPage() {
  const [params, setParams] = useSearchParams();
  const tab = TABS.find(([t]) => t === params.get("tab"))?.[0] ?? "performance";
  const split = SPLIT_TABS.find(([s]) => s === params.get("split"))?.[0] ?? "test";
  const population = params.get("population") ?? "text";
  return (
    <>
      <PageHeader eyebrow="Model intelligence" light="How well does it" strong="really work?" subtitle="Saved research results for the models, one data split at a time. Nothing here is recomputed, and the limits are part of the results." />
      <Link to="/models/data" className={buttonClass("quiet", "sm")}>
        Dataset and evaluation
      </Link>
      <Tabs label="Model views" panelId="models-panel" tabs={TABS} value={tab} onChange={(t) => setParams(t === "performance" ? {} : { tab: t }, { replace: true })} />
      <div id="models-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="space-y-6">
        {tab === "calibration" ? (
          <EvidencePanel />
        ) : (
          <Saved tab={tab} population={population} split={split} onChange={(p, s) => setParams({ population: p, split: s }, { replace: true })} />
        )}
      </div>
    </>
  );
}
