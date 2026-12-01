import { useNavigate } from "react-router-dom";
import CompareTable from "@/components/CompareTable";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import PageHeader from "@/components/ui/PageHeader";
import { ErrorState } from "@/components/ui/States";
import { useAnalysis } from "@/state/analysis";

export default function ComparePage() {
  const { demos, rows, comparing, compareError, loading, compareAll, pick } = useAnalysis();
  const navigate = useNavigate();

  const inspect = (id: string) => {
    const company = demos.find((d) => d.id === id);
    if (!company) return;
    navigate("/analyze");
    pick(company);
  };

  return (
    <>
      <PageHeader eyebrow="Compare companies" light="All examples," strong="ranked." subtitle="Run every company through the real models and see them side by side, highest score first." />
      <div className="flex flex-wrap items-center gap-4">
        <button type="button" onClick={() => void compareAll()} disabled={loading || demos.length === 0} className={buttonClass()}>
          {comparing ?? `Run comparison on all ${demos.length}`}
        </button>
        {comparing && <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand-300 border-t-transparent" aria-hidden />}
      </div>
      {compareError && <ErrorState message={compareError} />}
      {rows.length > 0 ? (
        <CompareTable rows={rows} onSelect={inspect} />
      ) : (
        !comparing && (
          <Card title="Nothing to show yet" subtitle="Press the button above. Each company takes a fraction of a second.">
            <p className="text-sm text-slate-400">Real companies and fictional examples are scored in one go.</p>
          </Card>
        )
      )}
    </>
  );
}
