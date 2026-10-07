import { fmtPct } from "@/lib/format";
import type { ReactNode } from "react";
import type { PredictResponse } from "@/lib/types";
import Gauge from "./Gauge";

const LEVEL: Record<string, { pill: string; text: string }> = {
  Low: { pill: "bg-emerald-500/10 text-emerald-300 ring-emerald-500/30", text: "text-emerald-400" },
  Medium: { pill: "bg-amber-500/10 text-amber-300 ring-amber-500/30", text: "text-amber-400" },
  High: { pill: "bg-red-500/10 text-red-300 ring-red-500/30", text: "text-red-400" },
};
const MODEL_COLOR: Record<string, string> = { Financial: "bg-sky-500", "NLP (MD&A)": "bg-violet-500", Fusion: "bg-indigo-600" };

const sign = (v: number, d = 3) => (v >= 0 ? "+" : "-") + Math.abs(v).toFixed(d);

export const Card = ({ title, subtitle, children, testId }: { title?: string; subtitle?: string; children: ReactNode; testId?: string }) => (
  <section className="rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-lg shadow-black/20" data-testid={testId}>
    {title && <h3 className="text-base font-semibold text-slate-100">{title}</h3>}
    {subtitle && <p className="mb-3 mt-0.5 text-sm text-slate-400">{subtitle}</p>}
    {children}
  </section>
);

function ModelCard({ name, score, pct, note }: { name: string; score: number; pct: number; note: string }) {
  return (
    <div className="rounded-xl border border-slate-700 bg-slate-800/60 p-4">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-slate-200">{name}</span>
        <span className="font-mono text-xs text-slate-400">score {score.toFixed(2)}</span>
      </div>
      <p className="mt-2 text-3xl font-bold tabular-nums text-slate-100">
        {fmtPct(pct)}
        <span className="ml-1 text-sm font-medium text-slate-400">th percentile</span>
      </p>
      <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-700" role="img" aria-label={`${name} percentile ${fmtPct(pct)}`}>
        <div className={`h-full rounded-full ${MODEL_COLOR[name]}`} style={{ width: `${Math.max(2, Math.min(100, pct))}%` }} />
      </div>
      <p className="mt-2 text-xs text-slate-400">{note}</p>
    </div>
  );
}

function Contribution({ label, value, max, detail }: { label: string; value: number; max: number; detail?: string }) {
  const width = Math.min(50, (Math.abs(value) / max) * 50);
  return (
    <li className="py-2">
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="text-slate-200">
          {label}
          {detail && <span className="ml-2 font-mono text-xs text-slate-400">{detail}</span>}
        </span>
        <span className={`shrink-0 font-mono text-xs ${value > 0 ? "text-red-400" : "text-emerald-400"}`}>
          {sign(value)} {value > 0 ? "raises" : "lowers"}
        </span>
      </div>
      <div className="relative mt-1.5 h-1.5 rounded-full bg-slate-800" aria-hidden>
        <div className="absolute inset-y-0 left-1/2 w-px bg-slate-600" />
        <div className={`absolute inset-y-0 rounded-full ${value > 0 ? "bg-red-400" : "bg-emerald-400"}`} style={value > 0 ? { left: "50%", width: `${width}%` } : { right: "50%", width: `${width}%` }} />
      </div>
    </li>
  );
}

export default function ResultsDashboard({ r, company, real = false }: { r: PredictResponse; company?: string; real?: boolean }) {
  const maxFin = Math.max(0.001, ...r.top_financial_factors.map((f) => Math.abs(f.contribution)));
  const maxTxt = Math.max(0.001, ...r.top_text_signals.map((s) => Math.abs(s.contribution)));
  const lvl = LEVEL[r.risk_level];
  const t = r.trace;
  return (
    <div className="space-y-5" data-testid="results">
      <Card testId="overall">
        {company && <p className="mb-2 text-sm font-medium text-slate-400">Result for {company}</p>}
        {real && (
          <div data-testid="real-note" className="mb-4 rounded-xl bg-sky-500/10 p-3 text-sm text-sky-200 ring-1 ring-sky-500/30">
            <strong>Real company, historical filing.</strong> The risk score ranks this filing against firm-years from the 1990s-2003. Nearly every large, modern company
            ranks high because (1) size is the model's main signal and (2) today's filings are much longer than the ones it learned from. Read the score as a
            statistical rank, not as a sign of fraud and not as an accusation.
          </div>
        )}
        <div className="grid items-center gap-6 md:grid-cols-[18rem_1fr]">
          <div className="flex justify-center">
            <Gauge percentile={r.fusion_percentile} level={r.risk_level} />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <span data-testid="risk-level" className={`rounded-full px-4 py-1.5 text-sm font-bold uppercase tracking-wide ring-1 ${lvl.pill}`}>
                {r.risk_level} risk
              </span>
              <span className="text-sm text-slate-400">fusion of financial + MD&amp;A signals</span>
            </div>
            <div className="mt-4 flex flex-wrap items-end gap-8">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Risk score (0-100 rank vs. training-period firm-years)</p>
                <p className={`text-5xl font-bold tabular-nums ${lvl.text}`} data-testid="fusion-percentile">
                  {fmtPct(r.fusion_percentile)}
                  <span className="ml-1 text-xl font-medium text-slate-400">th percentile</span>
                </p>
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Model score (fusion)</p>
                <p className="font-mono text-3xl font-semibold tabular-nums text-slate-200" data-testid="fusion-score">
                  {r.fusion_score.toFixed(2)}
                </p>
                <p className="text-xs text-slate-400">uncalibrated logit</p>
              </div>
            </div>
            <p className="mt-4 text-xs leading-relaxed text-slate-400">
              High = top 5% of training-period fusion scores (the pre-specified alert budget), Medium = top 5-20%, Low = the rest. This is a rank, not
              the probability of fraud: the base rate in the data is below 1%.
            </p>
          </div>
        </div>
        {r.warnings.length > 0 && (
          <ul className="mt-4 space-y-1 rounded-xl bg-amber-500/10 p-3 text-xs text-amber-200 ring-1 ring-amber-500/30" aria-label="Input notes">
            {r.warnings.map((w) => (
              <li key={w}>&bull; {w}</li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Model comparison" subtitle="Each model's score placed on the same percentile scale">
        <div className="grid gap-3 md:grid-cols-3">
          <ModelCard name="Financial" score={r.financial_score} pct={r.financial_percentile} note="Logistic regression on 49 financial features" />
          <ModelCard name="NLP (MD&A)" score={r.nlp_score} pct={r.nlp_percentile} note="TF-IDF word/bigram logistic regression" />
          <ModelCard name="Fusion" score={r.fusion_score} pct={r.fusion_percentile} note="Financial features + out-of-fold text score" />
        </div>
        <p className="mt-4 text-sm text-slate-300" data-testid="agreement">
          Financial and text models <strong>{r.model_agreement.label}</strong>: {r.model_agreement.note}
        </p>
        <p className="mt-3 rounded-xl bg-slate-800/60 p-3 text-xs leading-relaxed text-slate-400">
          Fusion combines financial and MD&amp;A signals. The research evaluation found only a small incremental gain over the financial baseline (test
          PR-AUC 0.0188 vs 0.0174), not robust in a later period and underpowered to confirm.
        </p>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Financial factors" subtitle="Contribution to the fusion score vs. an average training firm (coefficient x standardised value). Learned associations, not causes.">
          <ul className="divide-y divide-slate-800">
            {r.top_financial_factors.map((f) => (
              <Contribution key={f.feature} label={f.label} value={f.contribution} max={maxFin} detail={f.value === null ? undefined : `= ${Number(f.value.toPrecision(4))}`} />
            ))}
          </ul>
          <p className="mt-2 text-xs text-slate-400">Log-odds contributions; bar lengths scaled to the largest factor shown.</p>
        </Card>
        <Card title="Textual signals" subtitle="Words and phrases in this MD&A with the largest weight in the text model (coefficient x TF-IDF). Associations, not evidence of wrongdoing.">
          <ul className="divide-y divide-slate-800">
            {r.top_text_signals.map((s) => (
              <Contribution key={s.term} label={`"${s.term}"`} value={s.contribution} max={maxTxt} />
            ))}
          </ul>
          <p className="mt-2 text-xs text-slate-400">
            Text contribution to the fusion score: <span className="font-mono">{sign(r.text_contribution_to_fusion)}</span>
          </p>
        </Card>
      </div>

      <Card title="How this result was computed" subtitle="What the system actually did with your input" testId="trace">
        <ol className="grid gap-3 text-sm text-slate-300 md:grid-cols-2 lg:grid-cols-4">
          <li className="rounded-xl bg-slate-800/60 p-3">
            <span className="font-semibold">1. Financial features</span>
            <br />
            {t.financial_features_total - t.financial_features_imputed} of {t.financial_features_total} built from your items
            {t.financial_features_imputed > 0 && <>; {t.financial_features_imputed} filled with training medians</>}
            {t.financial_features_clipped > 0 && <>; {t.financial_features_clipped} clipped to the training range</>}.
          </li>
          <li className="rounded-xl bg-slate-800/60 p-3">
            <span className="font-semibold">2. Text features</span>
            <br />
            {t.text_characters.toLocaleString("en-US")} characters; {t.vocabulary_terms_matched.toLocaleString("en-US")} of {t.vocabulary_size.toLocaleString("en-US")} vocabulary terms found.
          </li>
          <li className="rounded-xl bg-slate-800/60 p-3">
            <span className="font-semibold">3. Models</span>
            <br />
            Financial, NLP and fusion logistic regressions, loaded once; nothing is retrained or stored.
          </li>
          <li className="rounded-xl bg-slate-800/60 p-3">
            <span className="font-semibold">4. Rank and explain</span>
            <br />
            Percentile vs. training-period scores in <span data-testid="timing">{r.timing_ms.toFixed(0)} ms</span>; model {r.model_version}.
          </li>
        </ol>
      </Card>
    </div>
  );
}
