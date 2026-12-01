import { useState } from "react";
import { Link } from "react-router-dom";
import { fetchDataset } from "@/api/client";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import PageHeader from "@/components/ui/PageHeader";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useRequest } from "@/hooks/useRequest";
import type { DatasetFacts } from "@/lib/types";
import ScrollArea from "@/components/ui/ScrollArea";

const n = (v: number) => v.toLocaleString("en-US");
const SPLITS: [string, string][] = [["train", "Training"], ["validation", "Validation"], ["test", "Test"], ["late", "Late period"], ["excluded_immature", "Excluded (labels too recent)"]];
const SOURCE_NAMES: Record<string, string> = {
  financials_and_labels: "Financial figures and labels", gvkey_cik_link: "Company identifier links", text: "Filing text", edgar_corpus_revision: "Text corpus revision",
};
const sentence = (name: string) => name.replace(/^test_/, "").replace(/_/g, " ");

function Version({ version }: { version: NonNullable<DatasetFacts["version"]> }) {
  const most = version.attrition[0]?.rows || 1;
  const peak = Math.max(1, ...version.positives_by_year.map((y) => y.positives));
  return (
    <>
      <Card testId="attrition" eyebrow={`${version.name}, built ${version.created_at.slice(0, 10)}`} title="From raw rows to usable filings" subtitle="Each step keeps only rows that pass it. Known cases are companies named in SEC enforcement releases.">
        <ol className="space-y-3">
          {version.attrition.map((s) => (
            <li key={s.step}>
              <p className="flex flex-wrap justify-between gap-3 text-sm">
                <span className="text-slate-100">{s.step}</span>
                <span className="font-mono text-xs text-slate-300">
                  {n(s.rows)} rows, {n(s.positives)} known cases
                </span>
              </p>
              <span className="mt-1 block h-2 rounded-full bg-brand-500" style={{ width: `${(s.rows / most) * 100}%` }} aria-hidden />
            </li>
          ))}
        </ol>
        <dl className="mt-4 grid gap-2 text-xs sm:grid-cols-2">
          {Object.entries(version.sources).map(([k, v]) => (
            <div key={k}>
              <dt className="text-slate-400">{SOURCE_NAMES[k] ?? k}</dt>
              <dd className="break-words text-slate-200">{v}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <Card testId="by-year" eyebrow="Labels" title="Known cases with usable text, by fiscal year">
        <ScrollArea label="From raw rows to usable filings">
          <ul className="flex h-40 min-w-[32rem] items-end gap-1">
            {version.positives_by_year.map((y) => (
              <li key={y.fiscal_year} className="flex flex-1 flex-col items-center justify-end gap-1" title={`FY${y.fiscal_year}: ${y.positives} known cases`}>
                <span className="text-[10px] text-slate-300">{y.positives}</span>
                <span className="w-full rounded-t bg-glow/70" style={{ height: `${(y.positives / peak) * 100}px` }} aria-hidden />
                <span className="text-[10px] text-slate-400">{String(y.fiscal_year).slice(2)}</span>
              </li>
            ))}
          </ul>
        </ScrollArea>
      </Card>
    </>
  );
}

function Splits({ splits }: { splits: NonNullable<DatasetFacts["splits"]> }) {
  const [population, setPopulation] = useState("text");
  const counts = splits.counts[population] ?? {};
  return (
    <Card testId="splits" eyebrow={`${splits.name}, frozen ${splits.created_at.slice(0, 10)}`} title="Time-ordered splits" subtitle="Cases that reach into a later period are removed from earlier fitting, so one case never sits on both sides.">
      <select aria-label="Which firm-years" value={population} onChange={(e) => setPopulation(e.target.value)} className="mb-3 rounded-full border border-white/10 bg-black/40 px-4 py-2 text-sm text-ink">
        {Object.keys(splits.counts).map((k) => (
          <option key={k} value={k}>
            {k === "text" ? "Firm-years with usable text" : "All firm-years"}
          </option>
        ))}
      </select>
      <ScrollArea label="Rows by data split">
        <table aria-label="Rows by data split" className="w-full text-sm">
          <thead className="text-xs text-slate-400">
            <tr>
              <th className="py-1 text-left font-medium">Split</th>
              <th className="py-1 text-left font-medium">Fiscal years</th>
              <th className="py-1 text-right font-medium">Rows</th>
              <th className="py-1 text-right font-medium">Known cases</th>
              <th className="py-1 text-right font-medium">Removed from fitting</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/10">
            {SPLITS.filter(([k]) => counts[k]).map(([k, label]) => (
              <tr key={k} data-testid={`split-${k}`}>
                <td className="py-2 text-slate-100">{label}</td>
                <td className="py-2 font-mono text-slate-300">{splits.periods[k]?.join("-") ?? "2012-2014"}</td>
                <td className="py-2 text-right font-mono">{n(counts[k].rows)}</td>
                <td className="py-2 text-right font-mono">{n(counts[k].positives)}</td>
                <td className="py-2 text-right font-mono text-slate-300">{n(counts[k].purged_positives ?? 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollArea>
      <p className="mt-3 break-all text-xs text-slate-400">
        Protocol {splits.protocol.file} v{splits.protocol.version}, SHA-256 {splits.protocol.sha256}. Split file SHA-256 {splits.file_sha256}.
      </p>
    </Card>
  );
}

function Leakage({ checks }: { checks: NonNullable<DatasetFacts["leakage_tests"]> }) {
  const [open, setOpen] = useState(false);
  const { passed, failed, skipped } = checks.summary;
  const skippedTests = checks.tests.filter((t) => t.outcome !== "passed");
  return (
    <Card testId="leakage" eyebrow="Leakage checks" title={`${passed} passed, ${failed} failed, ${skipped} skipped`} subtitle="As recorded when the splits were frozen. A skipped check is a control that could not be tested yet.">
      {skippedTests.length > 0 && (
        <ul className="mb-3 space-y-2 text-sm">
          {skippedTests.map((t) => (
            <li key={t.name} className="rounded-xl bg-amber-500/10 p-3 text-amber-100">
              <span className="font-semibold">
                {t.outcome}: {sentence(t.name)}
              </span>
              {t.reason && <span className="block text-xs text-amber-200">{t.reason}</span>}
            </li>
          ))}
        </ul>
      )}
      <button type="button" className={buttonClass("quiet", "sm")} aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? "Hide all checks" : `Show all ${checks.tests.length} checks`}
      </button>
      {open && (
        <ul className="mt-3 grid gap-1 text-xs sm:grid-cols-2">
          {checks.tests.map((t) => (
            <li key={t.name} className="flex justify-between gap-3 border-b border-white/[0.07] py-1">
              <span className="break-words text-slate-200">{sentence(t.name)}</span>
              <span className={t.outcome === "passed" ? "text-emerald-300" : "text-amber-300"}>{t.outcome}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Facts() {
  const { data, error, retry } = useRequest("dataset", fetchDataset);
  if (error) return <ErrorState message={error} onRetry={retry} />;
  if (!data) return <LoadingState message="Loading the dataset records..." />;
  return (
    <>
      {data.unavailable.length > 0 && (
        <p role="note" className="rounded-xl bg-amber-500/10 p-4 text-sm text-amber-200 ring-1 ring-amber-400/30">
          Some records could not be read, so parts are missing: {data.unavailable.join(", ")}.
        </p>
      )}
      {data.version ? <Version version={data.version} /> : <Card title="Dataset record not available" />}
      {data.splits ? <Splits splits={data.splits} /> : <Card title="Split record not available" />}
      {data.leakage_tests && <Leakage checks={data.leakage_tests} />}
      {data.issues.length > 0 && (
        <Card testId="issues" eyebrow="Open issues" title="Recorded problems with the data" subtitle="Copied from the records as written at the time.">
          {data.issues.map((group) => (
            <div key={group.recorded} className="mb-4">
              <p className="mb-1 text-xs font-semibold uppercase tracking-[0.12em] text-slate-400">Recorded {group.recorded}</p>
              <ul className="list-disc space-y-1 pl-5 text-sm text-slate-300">
                {group.items.map((i) => (
                  <li key={i}>{i}</li>
                ))}
              </ul>
            </div>
          ))}
        </Card>
      )}
      {data.v2 && (
        <Card testId="dataset-v2" eyebrow="Dataset v2" title={data.v2.status === "stopped" ? "Stopped: too few cases" : "Case count"} subtitle="A newer dataset was considered. Its case count had to reach a minimum before any text was collected or any model built. No results come from it.">
          <table aria-label="Dataset v2 case counts" className="w-full text-sm">
            <thead className="text-xs text-slate-400">
              <tr>
                <th className="py-1 text-left font-medium">Set</th>
                <th className="py-1 text-right font-medium">Events found</th>
                <th className="py-1 text-right font-medium">Minimum</th>
                <th className="py-1 text-right font-medium">Met</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/10">
              {data.v2.gate.map((g) => (
                <tr key={g.set}>
                  <td className="py-2 text-slate-100">{g.set.replace(/_/g, " ")}</td>
                  <td className="py-2 text-right font-mono">{n(g.events)}</td>
                  <td className="py-2 text-right font-mono">{n(g.minimum)}</td>
                  <td className="py-2 text-right">{g.met ? "yes" : "no"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  );
}

export default function DatasetPage() {
  return (
    <>
      <PageHeader eyebrow="Dataset and evaluation" light="What the results" strong="rest on." subtitle="The frozen dataset, how it was split, the checks against leakage, and the problems that remain." />
      <Link to="/models" className={buttonClass("quiet", "sm")}>
        Model results
      </Link>
      <Facts />
    </>
  );
}
