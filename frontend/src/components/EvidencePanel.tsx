import { useEffect, useState } from "react";
import { fetchEvidence } from "@/api/client";
import type { BandRow, Evidence, PeriodEvidence } from "@/lib/types";
import { GainChart, Legend, MiniBar, MODEL_STYLE, ReliabilityChart, StackedBar } from "./Charts";
import Card from "./ui/Card";
import ScrollArea from "@/components/ui/ScrollArea";

type Period = "test" | "late";
type ModelKey = "financial" | "nlp" | "fusion";
const PERIOD_LABEL: Record<Period, string> = { test: "Test years 2004-2008", late: "Later years 2009-2011" };
const pct = (v: number, d = 1) => `${(v * 100).toFixed(d)}%`;
const auc = (v: number | null) => (v === null ? "n/a" : v.toFixed(2));

function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: [T, string][]; onChange: (v: T) => void; label: string }) {
  return (
    <div className="inline-flex rounded-xl border border-white/10 bg-white/5 p-1" role="group" aria-label={label}>
      {options.map(([v, text]) => (
        <button key={v} type="button" onClick={() => onChange(v)} aria-pressed={value === v}
          className={`rounded-lg px-3.5 py-1.5 text-sm font-medium transition ${value === v ? "bg-brand-500/30 text-white ring-1 ring-brand-400/40" : "text-slate-400 hover:text-white"}`}>
          {text}
        </button>
      ))}
    </div>
  );
}

const Plain = ({ children }: { children: React.ReactNode }) => (
  <p className="mt-4 rounded-2xl bg-white/[0.04] p-4 text-sm leading-relaxed text-slate-300">
    <span className="mr-2 font-semibold text-brand-300">In plain English:</span>
    {children}
  </p>
);

function BandTable({ rows, firstLabel, totalCases }: { rows: BandRow[]; firstLabel: string; totalCases: number }) {
  const maxPrev = Math.max(...rows.map((r) => r.prevalence), 0.0001);
  const maxFlag = Math.max(...rows.map((r) => r.share_flagged), 0.0001);
  return (
    <ScrollArea label={`Results by ${firstLabel.toLowerCase()}`}>
      <table aria-label={`Results by ${firstLabel.toLowerCase()}`} className="w-full text-sm">
        <thead>
          <tr className="border-b border-white/10 text-left text-xs uppercase tracking-wide text-slate-400">
            <th className="py-2 pr-3 font-medium">{firstLabel}</th>
            <th className="px-3 py-2 text-right font-medium">Filings</th>
            <th className="px-3 py-2 text-right font-medium">Known cases</th>
            <th className="px-3 py-2 font-medium">Share that are cases</th>
            <th className="px-3 py-2 font-medium">Flagged by fusion</th>
            <th className="px-3 py-2 text-right font-medium">Cases caught</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.band} className="border-b border-white/5">
              <td className="py-2 pr-3 text-slate-200">{r.band}</td>
              <td className="px-3 py-2 text-right tabular-nums">{r.rows.toLocaleString("en-US")}</td>
              <td className="px-3 py-2 text-right tabular-nums">
                {r.positives} <span className="text-xs text-slate-400">({totalCases ? Math.round((r.positives / totalCases) * 100) : 0}%)</span>
              </td>
              <td className="px-3 py-2"><MiniBar value={r.prevalence} max={maxPrev} color="bg-brand-500" format={(v) => pct(v, 2)} /></td>
              <td className="px-3 py-2"><MiniBar value={r.share_flagged} max={maxFlag} color="bg-glow" format={(v) => pct(v, 1)} /></td>
              <td className="px-3 py-2 text-right tabular-nums">{r.positives_caught}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollArea>
  );
}

function Sections({ p, ev }: { p: PeriodEvidence; ev: Evidence }) {
  const [model, setModel] = useState<ModelKey>("fusion");
  const m = p.models[model];
  const c = p.capture_at_5pct;
  const topBin = m.reliability[m.reliability.length - 1];
  const caught = c.fusion.tp;
  const largest = p.by_size.find((b) => b.band.startsWith("Largest"));
  const yearAuc = (k: ModelKey) => (r: PeriodEvidence["by_year"][number]) => r[`roc_auc_${k}` as const];
  const yearVals = p.by_year.flatMap((r) => (["financial", "nlp", "fusion"] as ModelKey[]).map((k) => yearAuc(k)(r))).filter((v): v is number => v !== null);
  const yMin = Math.min(...yearVals);
  const yMax = Math.max(...yearVals);
  const overconfident = topBin.mean_predicted > topBin.observed_rate;
  return (
    <div className="space-y-6" data-testid="evidence-body">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["Filings analysed", p.rows.toLocaleString("en-US"), "in this period"],
          ["Known cases", String(p.positives), `${pct(p.prevalence, 2)} of filings`],
          ["Cases caught", `${caught} of ${p.positives}`, `fusion, top 5% flagged (${pct(caught / p.positives, 0)}); random finds ${pct(0.05, 0)}`],
          ["Brier skill (fusion)", p.models.fusion.brier_skill_vs_train_prevalence.toFixed(3), "0 = no better than a constant guess"],
        ].map(([k, v, s]) => (
          <div key={k} className="glass-tile p-4">
            <p className="label-eyebrow">{k}</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums text-white">{v}</p>
            <p className="mt-0.5 text-xs text-slate-400">{s}</p>
          </div>
        ))}
      </div>

      <Card eyebrow="1 · Calibration" title="Can the scores be read as chances?" subtitle="Filings are sorted by predicted chance and cut into 8 equal groups. A trustworthy model sits on the dashed line." testId="calibration">
        <div className="mb-3"><Segmented<ModelKey> label="Model" value={model} onChange={setModel} options={[["fusion", "Fusion"], ["financial", "Financial"], ["nlp", "Text (NLP)"]]} /></div>
        <div className="grid items-center gap-6 lg:grid-cols-[1fr_20rem]">
          <ReliabilityChart bins={m.reliability} color={MODEL_STYLE[model].color} label={MODEL_STYLE[model].label} />
          <dl className="space-y-3 text-sm">
            <div><dt className="text-xs uppercase tracking-wide text-slate-400">Brier score (lower is better)</dt><dd className="text-xl font-semibold tabular-nums text-white" data-testid="brier">{m.brier.toFixed(5)}</dd><dd className="text-xs text-slate-400">95% range {m.brier_ci95[0].toFixed(5)} to {m.brier_ci95[1].toFixed(5)}</dd></div>
            <div><dt className="text-xs uppercase tracking-wide text-slate-400">Constant guess at the training rate</dt><dd className="text-lg tabular-nums text-slate-200">{p.reference_brier_train_prevalence.toFixed(5)}</dd></div>
            <div><dt className="text-xs uppercase tracking-wide text-slate-400">Average predicted vs. actual</dt><dd className="text-lg tabular-nums text-slate-200">{pct(m.mean_predicted, 2)} vs. {pct(m.observed_rate, 2)}</dd></div>
          </dl>
        </div>
        {model === "nlp" ? (
          <Plain>The text model was trained with extra weight on the rare cases, so its raw chances are inflated on purpose (about {pct(m.mean_predicted, 0)} predicted against {pct(m.observed_rate, 1)} real). Its <em>ranking</em> is usable, but its percentages are not chances.</Plain>
        ) : (
          <Plain>
            On average the model's chance ({pct(m.mean_predicted, 2)}) matches reality ({pct(m.observed_rate, 2)}), so the scale is roughly right. But its Brier score is almost the same as a constant guess ({m.brier.toFixed(5)} vs. {p.reference_brier_train_prevalence.toFixed(5)}), meaning it sorts filings only a little.
            In the highest-scoring group it predicts {pct(topBin.mean_predicted, 1)} and {pct(topBin.observed_rate, 1)} were known cases: it is {overconfident ? "over-confident" : "under-confident"} at the top.
          </Plain>
        )}
      </Card>

      <Card eyebrow="2 · Finding the cases" title="How many known cases does each model catch?" subtitle="Flag the highest-scored filings first. The further a line is above the dashed 'random' line, the better." delay={40} testId="gain">
        <div className="grid items-center gap-6 lg:grid-cols-[1fr_22rem]">
          <div>
            <GainChart fractions={p.gain.fractions} models={p.gain.models} />
            <Legend keys={["financial", "nlp", "fusion"]} />
          </div>
          <div>
            <p className="mb-2 text-sm font-semibold text-white">Who catches what at the 5% budget?</p>
            <StackedBar parts={[
              { label: "Both models", value: c.both_financial_and_text, color: "#00d4ff" },
              { label: "Financial only", value: c.financial_only, color: "#1677ff" },
              { label: "Text only", value: c.text_only, color: "#b3b1e6" },
              { label: "Missed by both", value: c.neither, color: "#475569" },
            ]} />
            <p className="mt-3 text-xs leading-relaxed text-slate-400">Fusion flags {c.fusion.flagged} filings, catching {c.fusion.tp} known cases and raising {c.fusion.fp} false alarms (precision {pct(c.fusion.tp / c.fusion.flagged, 1)}).</p>
          </div>
        </div>
        <Plain>
          If we flag the top 5% of filings, fusion finds {caught} of the {p.positives} known cases ({pct(caught / p.positives, 0)}). Random guessing would find about 5%. That is a real but modest edge. The two models mostly catch <em>different</em> cases, and most cases ({c.neither} of {c.positives}) are missed by both.
        </Plain>
      </Card>

      <Card eyebrow="3 · Who gets flagged" title="Company size" subtitle="Size groups use cut-offs from the training years. This is the main reason for the weak overall accuracy." delay={40} testId="by-size">
        <BandTable rows={p.by_size} firstLabel="Size group (total assets)" totalCases={p.positives} />
        <Plain>
          {largest ? <>Larger companies are more often known cases ({pct(largest.prevalence, 2)} in the largest group), and the model flags almost only them: {pct(largest.share_flagged, 0)} of the largest group is flagged against about 0% of the rest. </> : null}
          So much of the "signal" is simply size. This is why real big companies score high in the app.
        </Plain>
        <p className="mt-3 text-xs text-slate-400">{ev.unavailable.join(" ")}</p>
      </Card>

      <Card eyebrow="4 · Text length" title="Length of the MD&A text" subtitle="Cut-offs from the training years." delay={40} testId="by-length">
        <BandTable rows={p.by_text_length} firstLabel="Text length group" totalCases={p.positives} />
        <Plain>Longer reports contain most of the cases and most of the flags. Length partly tracks company size, so it should not be read as an independent warning sign.</Plain>
      </Card>

      <Card eyebrow="5 · Over time" title="Does it hold up year by year?" subtitle="ROC-AUC per fiscal year (0.5 = coin flip, 1 = perfect). Few cases per year, so expect noise." delay={40} testId="by-year">
        <ScrollArea label="Results by fiscal year">
          <table aria-label="Results by fiscal year" className="w-full text-sm">
            <thead>
              <tr className="border-b border-white/10 text-left text-xs uppercase tracking-wide text-slate-400">
                <th className="py-2 pr-3 font-medium">Fiscal year</th>
                <th className="px-3 py-2 text-right font-medium">Filings</th>
                <th className="px-3 py-2 text-right font-medium">Known cases</th>
                {(["financial", "nlp", "fusion"] as ModelKey[]).map((k) => (<th key={k} className="px-3 py-2 text-right font-medium" style={{ color: MODEL_STYLE[k].color }}>{MODEL_STYLE[k].label}</th>))}
              </tr>
            </thead>
            <tbody>
              {p.by_year.map((r) => (
                <tr key={r.fyear} className="border-b border-white/5">
                  <td className="py-2 pr-3 font-medium text-slate-200">{r.fyear}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{r.rows.toLocaleString("en-US")}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{r.positives}</td>
                  {(["financial", "nlp", "fusion"] as ModelKey[]).map((k) => (<td key={k} className="px-3 py-2 text-right tabular-nums">{auc(yearAuc(k)(r))}</td>))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
        <Plain>Every model stays a little above a coin flip in every year shown (about {yMin.toFixed(2)} to {yMax.toFixed(2)}), but no year is strong and the numbers move around. A much stronger model would score well above that range.</Plain>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card eyebrow="6 · Disagreement" title="When the two models disagree" delay={40} testId="disagreement">
          <p className="text-sm leading-relaxed text-slate-300">
            The financial and text models rank a filing far apart in <strong className="text-white">{pct(p.disagreement.share_of_rows, 0)}</strong> of cases. In those, {pct(p.disagreement.prevalence_when_disagree ?? 0, 2)} are known cases, against {pct(p.disagreement.prevalence_when_agree, 2)} when they agree ({p.disagreement.positives_in_disagreement} known cases sit in the disagreement group).
          </p>
          <p className="mt-3 text-xs text-slate-400">{(p.disagreement.prevalence_when_disagree ?? 0) <= p.disagreement.prevalence_when_agree ? "Disagreement alone is not a warning sign here: those filings are not more often known cases. " : "Filings where they disagree are somewhat more often known cases. "}The two models look at very different information, so some disagreement is normal.</p>
        </Card>
        <Card eyebrow="7 · Top of the list" title="Highest-ranked filings" subtitle="Internal company IDs only (the research data has no names)." delay={80} testId="top-ranked">
          <ol className="space-y-1 text-sm">
            {p.top_ranked.slice(0, 10).map((r) => (
              <li key={r.rank} className="flex items-center justify-between gap-3 rounded-lg bg-white/[0.03] px-3 py-1.5">
                <span className="text-slate-300"><span className="mr-2 text-slate-400">#{r.rank}</span>ID {r.gvkey} &middot; FY{r.fyear}</span>
                <span className={r.known_case ? "font-semibold text-glow" : "text-slate-400"}>{r.known_case ? "known case" : "not a known case"}</span>
              </li>
            ))}
          </ol>
          <p className="mt-3 text-xs text-slate-400">{p.top_ranked.slice(0, 10).filter((r) => r.known_case).length} of the top 10 are known cases.</p>
        </Card>
      </div>

      <Card eyebrow="Read this" title="Limits of this analysis" delay={40}>
        <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-slate-300">
          {ev.caveats.map((c) => (<li key={c}>{c}</li>))}
          <li>Computed only from saved results: no model was re-run, re-tuned or recalibrated, and the one-look test log was not touched.</li>
          <li>Chances are the model's own (the sigmoid of its score). A calibrated version would need the validation scores, which were not saved.</li>
        </ul>
      </Card>
    </div>
  );
}

export default function EvidencePanel() {
  const [ev, setEv] = useState<Evidence | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [period, setPeriod] = useState<Period>("test");
  useEffect(() => {
    fetchEvidence().then(setEv).catch((e: Error) => setError(e.message));
  }, []);
  if (error) return <div role="alert" className="rounded-2xl border border-red-400/40 bg-red-500/10 p-4 text-sm text-red-200">{error}</div>;
  if (!ev) return <p className="text-sm text-slate-400">Loading the analysis...</p>;
  return (
    <div className="space-y-6">
      <Segmented<Period> label="Period" value={period} onChange={setPeriod} options={(["test", "late"] as Period[]).map((k) => [k, PERIOD_LABEL[k]] as [Period, string])} />
      <Sections key={period} p={ev.periods[period]} ev={ev} />
    </div>
  );
}
