import { useState, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { fetchCompany, messageOf } from "@/api/client";
import { buttonClass } from "@/components/ui/button";
import RiskBadge from "@/components/ui/RiskBadge";
import { ErrorState, LoadingState } from "@/components/ui/States";
import Tabs from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import DriversTab from "@/features/companies/DriversTab";
import HistoryTab from "@/features/companies/HistoryTab";
import PeersTab from "@/features/companies/PeersTab";
import SummaryTab from "@/features/companies/SummaryTab";
import { useRequest } from "@/hooks/useRequest";
import { downloadCaseFile } from "@/lib/download";
import type { CompanyInvestigation } from "@/lib/types";
import { useAnalysis } from "@/state/analysis";
import { PUBLIC_DEMO } from "@/lib/publicDemo";

type Tab = "summary" | "drivers" | "history" | "peers";
const TABS: [Tab, string][] = [["summary", "Summary"], ["drivers", "Drivers"], ["history", "History"], ["peers", "Peers"]];

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-[0.12em] text-slate-400">{label}</dt>
      <dd className="mt-0.5 break-words text-sm text-slate-100">{children}</dd>
    </div>
  );
}

function Header({ data }: { data: CompanyInvestigation }) {
  const { company, request, result, investigation } = data;
  const { savedCompanies, saveCompany, demos, pick, loading } = useAnalysis();
  const navigate = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState<"case" | "file" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const savedId = savedCompanies[company.id];
  const demo = demos.find((d) => d.id === company.id);
  const filing = investigation.source.filing;
  const t = result.trace;

  const run = async (kind: "case" | "file") => {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "case") await saveCompany(company.id, request);
      else {
        await downloadCaseFile(request, company.name);
        toast("Case file downloaded");
      }
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <header className="animate-fade-up space-y-5">
      <div>
        <p className="label-eyebrow">{company.real ? "Real company, historical filing" : "Fictional, synthetic example"}</p>
        <div className="mt-2 flex flex-wrap items-center gap-4">
          <h1 className="text-4xl font-extrabold tracking-tight text-white md:text-5xl">{company.name.replace(" (synthetic)", "")}</h1>
          <RiskBadge testId="company-level" level={result.risk_level} className="px-4 py-1.5 text-sm font-bold uppercase tracking-wide">
            {result.risk_level} risk rank
          </RiskBadge>
        </div>
        {company.real && (
          <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-300">
            Large modern companies rank high mainly because the model leans on size and today's filings are much longer than those it learned from. This is not an accusation.
          </p>
        )}
      </div>

      <dl className="glass grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-4">
        <Fact label="Fiscal year">{company.fiscal_year ?? "Not given"}</Fact>
        <Fact label="SEC CIK">
          {filing ? (
            <a href={`https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${filing.cik}`} target="_blank" rel="noreferrer" className="text-glow underline underline-offset-2">
              {filing.cik} (opens sec.gov)
            </a>
          ) : (
            "None (fictional)"
          )}
        </Fact>
        <Fact label="Ticker">Not available</Fact>
        <Fact label="Industry">Not available</Fact>
        <Fact label="Text analysed">MD&A (Item 7) only, {t.text_characters.toLocaleString("en-US")} characters</Fact>
        <Fact label="Source file">{filing?.filename ?? "None"}</Fact>
        <Fact label="Financial coverage">
          {t.financial_features_total - t.financial_features_imputed} of {t.financial_features_total} features; {t.financial_features_imputed} estimated, {t.financial_features_clipped} clipped
        </Fact>
        <Fact label="Text coverage">{t.vocabulary_terms_matched.toLocaleString("en-US")} model terms found</Fact>
      </dl>

      <div className="flex flex-wrap gap-3">
        {PUBLIC_DEMO ? null : savedId === undefined ? (
          <button type="button" className={buttonClass()} disabled={busy !== null} onClick={() => void run("case")}>
            {busy === "case" ? "Saving..." : "Save case"}
          </button>
        ) : (
          <Link to={`/cases/${savedId}`} className={buttonClass()}>
            Saved as case {savedId}. Open it
          </Link>
        )}
        <button type="button" className={buttonClass("quiet")} disabled={busy !== null} onClick={() => void run("file")}>
          {busy === "file" ? "Preparing..." : "Download case file"}
        </button>
        <button
          type="button"
          className={buttonClass("quiet")}
          disabled={!demo || loading}
          onClick={() => {
            if (!demo) return;
            navigate("/analyze");
            pick(demo);
          }}
        >
          Open in Analyze
        </button>
        <Link to={`/companies/${company.id}/evidence`} className={buttonClass("quiet")}>
          Explore the evidence
        </Link>
        <Link to={`/companies/${company.id}/ask`} className={buttonClass("quiet")}>
          Ask this filing
        </Link>
        <Link to={`/compare?ids=${company.id}&tab=ranking`} className={buttonClass("quiet")}>
          Compare
        </Link>
        <Link to="/companies" className={buttonClass("quiet")}>
          All companies
        </Link>
      </div>
      {error && <ErrorState message={error} />}
    </header>
  );
}

export default function CompanyPage() {
  const { id = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const tab = TABS.find(([t]) => t === params.get("tab"))?.[0] ?? "summary";
  const { data, error, retry } = useRequest(`company:${id}`, () => fetchCompany(id));

  if (error)
    return (
      <>
        <ErrorState message={error} onRetry={retry} />
        <Link to="/companies" className={buttonClass("quiet")}>
          All companies
        </Link>
      </>
    );
  if (!data) return <LoadingState message="Gathering the company's results..." />;

  return (
    <>
      <Header key={id} data={data} />
      <Tabs label="Company views" panelId="company-panel" tabs={TABS} value={tab} onChange={(next) => setParams(next === "summary" ? {} : { tab: next }, { replace: true })} />
      <div id="company-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="space-y-6">
        {tab === "summary" && <SummaryTab result={data.result} />}
        {tab === "drivers" && <DriversTab key={id} data={data} />}
        {tab === "history" && <HistoryTab key={id} id={id} real={data.company.real} />}
        {tab === "peers" && <PeersTab peers={data.investigation.peers} />}
      </div>
    </>
  );
}
