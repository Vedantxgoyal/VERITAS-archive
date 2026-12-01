import { Link, useParams, useSearchParams } from "react-router-dom";
import { fetchCompany, fetchPassages, investigate } from "@/api/client";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import { ErrorState, LoadingState } from "@/components/ui/States";
import EvidenceExplorer from "@/features/evidence/EvidenceExplorer";
import { useRequest } from "@/hooks/useRequest";
import type { InvestigateResponse, PassageIndex, PredictRequest } from "@/lib/types";
import { useAnalysis } from "@/state/analysis";

type Loaded = { data: InvestigateResponse; index: PassageIndex; request: PredictRequest };

function Explorer({ requestKey, load, back }: { requestKey: string; load: () => Promise<Loaded>; back: { to: string; label: string } }) {
  const { data, error, retry } = useRequest(requestKey, load);
  const passage = Number(useSearchParams()[0].get("passage")) || null;
  const source = data?.index.source;
  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="label-eyebrow">Evidence explorer</p>
          <h1 className="mt-1 text-3xl tracking-tight text-white">
            <span className="font-extrabold">{source ? source.company.replace(" (synthetic)", "") : "Loading"}</span>
            {source?.fiscal_year ? <span className="ml-3 font-light">FY{source.fiscal_year}</span> : null}
          </h1>
          {source && <p className="mt-1 text-sm text-slate-300">{source.description} Highlights show where influential wording sits. They are not evidence of wrongdoing.</p>}
        </div>
        <Link to={back.to} className={buttonClass("quiet", "sm")}>
          {back.label}
        </Link>
      </header>
      {error ? <ErrorState message={error} onRetry={retry} /> : data ? <EvidenceExplorer key={requestKey} data={data.data} index={data.index} request={data.request} startAt={passage} /> : <LoadingState message="Locating the passages..." />}
    </>
  );
}

export function CompanyEvidencePage() {
  const { id = "" } = useParams();
  return (
    <Explorer
      key={id}
      requestKey={`evidence:${id}`}
      back={{ to: `/companies/${id}`, label: "Company page" }}
      load={async () => {
        const data = await fetchCompany(id);
        return { data, index: await fetchPassages(data.request), request: data.request };
      }}
    />
  );
}

function Current({ request, id }: { request: PredictRequest; id: number }) {
  return (
    <Explorer
      requestKey={`evidence:current:${id}`}
      back={{ to: "/analyze", label: "Back to the analysis" }}
      load={async () => {
        const [data, index] = await Promise.all([investigate(request), fetchPassages(request)]);
        return { data, index, request };
      }}
    />
  );
}

/** The explorer for the filing last analysed on the Analyze page, including one typed by the user. */
export function CurrentEvidencePage() {
  const { analysed } = useAnalysis();
  if (analysed) return <Current request={analysed.request} id={analysed.id} />;
  return (
    <>
      <h1 className="sr-only">Evidence explorer</h1>
      <Card title="No analysis yet" subtitle="Analyze a filing first, then open its evidence here. Reloading the page clears an analysis.">
        <div className="flex gap-3">
          <Link to="/analyze" className={buttonClass()}>
            Analyze a filing
          </Link>
          <Link to="/evidence" className={buttonClass("quiet")}>
            Choose a company
          </Link>
        </div>
      </Card>
    </>
  );
}
