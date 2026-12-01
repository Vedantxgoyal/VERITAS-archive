import { Link, useParams } from "react-router-dom";
import { fetchCompany } from "@/api/client";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import { ErrorState, LoadingState } from "@/components/ui/States";
import AskPanel from "@/features/ask/AskPanel";
import { useRequest } from "@/hooks/useRequest";
import { useAnalysis } from "@/state/analysis";

function Heading({ name, note, back }: { name: string; note: string; back: { to: string; label: string } }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <p className="label-eyebrow">Ask the filing</p>
        <h1 className="mt-1 text-3xl font-extrabold tracking-tight text-white">{name}</h1>
        <p className="mt-1 text-sm text-slate-300">{note}</p>
      </div>
      <Link to={back.to} className={buttonClass("quiet", "sm")}>
        {back.label}
      </Link>
    </header>
  );
}

export function CompanyAskPage() {
  const { id = "" } = useParams();
  const { data, error, retry } = useRequest(`ask:${id}`, () => fetchCompany(id));
  if (error) return <ErrorState message={error} onRetry={retry} />;
  if (!data) return <LoadingState message="Opening the filing..." />;
  const year = data.company.fiscal_year ? ` FY${data.company.fiscal_year}.` : "";
  return (
    <>
      <Heading name={data.company.name.replace(" (synthetic)", "")} note={`${data.investigation.source.description}${year} Only the MD&A (Item 7) text is searched.`} back={{ to: `/companies/${id}`, label: "Company page" }} />
      <AskPanel key={id} request={data.request} explorer={`/companies/${id}/evidence`} />
    </>
  );
}

/** The search for the filing last analysed on the Analyze page, including one typed by the user. */
export function CurrentAskPage() {
  const { analysed, active } = useAnalysis();
  if (!analysed)
    return (
      <>
        <h1 className="sr-only">Ask the filing</h1>
        <Card title="No analysis yet" subtitle="Analyze a filing first, then ask about it here. Reloading the page clears an analysis.">
          <div className="flex gap-3">
            <Link to="/analyze" className={buttonClass()}>
              Analyze a filing
            </Link>
            <Link to="/ask" className={buttonClass("quiet")}>
              Choose a company
            </Link>
          </div>
        </Card>
      </>
    );
  return (
    <>
      <Heading name={active?.name.replace(" (synthetic)", "") ?? "Your filing"} note="The MD&A text of the analysis you ran." back={{ to: "/analyze", label: "Back to the analysis" }} />
      <AskPanel key={analysed.id} request={analysed.request} explorer="/evidence/current" />
    </>
  );
}
