import type { ReactNode } from "react";
import { fmtPct } from "@/lib/format";
import { useMounted } from "@/lib/motion";
import type { PredictResponse } from "@/lib/types";
import AnimatedNumber from "./AnimatedNumber";
import Gauge from "./Gauge";
import Reveal from "./Reveal";

const LEVEL: Record<string, { pill: string; text: string }> = {
  Low: { pill: "bg-emerald-500/10 text-emerald-300 ring-emerald-500/30", text: "text-emerald-400" },
  Medium: { pill: "bg-amber-500/10 text-amber-300 ring-amber-500/30", text: "text-amber-400" },
  High: { pill: "bg-red-500/10 text-red-300 ring-red-500/30", text: "text-red-400" },
};
const MODEL_COLOR: Record<string, string> = { Financial: "bg-sky-400", "NLP (MD&A)": "bg-violet-400", Fusion: "bg-indigo-400" };

const sign = (v: number, d = 3) => (v >= 0 ? "+" : "-") + Math.abs(v).toFixed(d);

/** A glass card that fades in as it scrolls into view. */
export const Card = ({ title, subtitle, children, testId, delay = 0, eyebrow }: { title?: string; subtitle?: string; children: ReactNode; testId?: string; delay?: number; eyebrow?: string }) => (
  <Reveal delay={delay}>
    <section className="glass p-6 md:p-7" data-testid={testId}>
      {eyebrow && <p className="label-eyebrow mb-1">{eyebrow}</p>}
      {title && <h3 className="text-lg font-semibold tracking-tight text-white">{title}</h3>}
      {subtitle && <p className="mb-4 mt-1 text-sm leading-relaxed text-slate-400">{subtitle}</p>}
      {children}
    </section>
  </Reveal>
);

function GrowBar({ pct, color }: { pct: number; color: string }) {
  const on = useMounted();
  return (
    <div className="h-2 overflow-hidden rounded-full bg-white/10" role="img" aria-label={`percentile ${fmtPct(pct)}`}>
      <div className={`h-full rounded-full ${color} transition-[width] duration-[1200ms] ease-out`} style={{ width: on ? `${Math.max(2, Math.min(100, pct))}%` : "0%" }} />
    </div>
  );
}

function ModelCard({ name, score, pct, note }: { name: string; score: number; pct: number; note: string }) {
  return (
    <div className="glass-tile p-4 transition duration-300 hover:-translate-y-0.5 hover:bg-white/[0.07]">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-slate-100">{name}</span>
        <span className="font-mono text-xs text-slate-400">score {score.toFixed(2)}</span>
      </div>
      <p className="mt-2 text-3xl font-semibold tabular-nums text-white">
        <AnimatedNumber value={pct} format={fmtPct} />
        <span className="ml-1 text-sm font-medium text-slate-400">th percentile</span>
      </p>
      <div className="mt-3">
        <GrowBar pct={pct} color={MODEL_COLOR[name]} />
      </div>
      <p className="mt-3 text-xs text-slate-400">{note}</p>
    </div>
  );
}

function Contribution({ label, value, max, detail }: { label: string; value: number; max: number; detail?: string }) {
  const on = useMounted();
  const width = on ? Math.min(50, (Math.abs(value) / max) * 50) : 0;
  return (
    <li className="py-2.5">
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="text-slate-200">
          {label}
          {detail && <span className="ml-2 font-mono text-xs text-slate-500">{detail}</span>}
        </span>
        <span className={`shrink-0 font-mono text-xs ${value > 0 ? "text-red-300" : "text-emerald-300"}`}>
          {sign(value)} {value > 0 ? "raises" : "lowers"}
        </span>
      </div>
      <div className="relative mt-2 h-1.5 rounded-full bg-white/10" aria-hidden>
        <div className="absolute inset-y-0 left-1/2 w-px bg-white/30" />
        <div
          className={`absolute inset-y-0 rounded-full transition-[width] duration-1000 ease-out ${value > 0 ? "bg-red-400" : "bg-emerald-400"}`}
          style={value > 0 ? { left: "50%", width: `${width}%` } : { right: "50%", width: `${width}%` }}
        />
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
    <div className="space-y-6" data-testid="results">
      <Card testId="overall" eyebrow={company ? `Result for ${company}` : "Your result"}>
        {real && (
          <div data-testid="real-note" className="mb-5 rounded-2xl bg-sky-500/10 p-4 text-sm leading-relaxed text-sky-100 ring-1 ring-sky-400/30">
            <strong>Real company, historical filing.</strong> The risk score ranks this filing against firm-years from the 1990s-2003. Nearly every large, modern company
            ranks high because (1) size is the model's main signal and (2) today's filings are much longer than the ones it learned from. Read the score as a
            statistical rank, not as a sign of fraud and not as an accusation.
          </div>
        )}
        <div className="grid items-center gap-8 md:grid-cols-[18rem_1fr]">
          <div className="flex justify-center">
            <Gauge percentile={r.fusion_percentile} level={r.risk_level} />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <span data-testid="risk-level" className={`rounded-full px-4 py-1.5 text-sm font-bold uppercase tracking-wide ring-1 ${lvl.pill}`}>
                {r.risk_level} risk
              </span>
              <span className="text-sm text-slate-400">financial + MD&amp;A fusion</span>
            </div>
            <div className="mt-5 flex flex-wrap items-end gap-10">
              <div>
                <p className="label-eyebrow">Risk score</p>
                <p className={`text-6xl font-semibold tabular-nums tracking-tight ${lvl.text}`} data-testid="fusion-percentile">
                  <AnimatedNumber value={r.fusion_percentile} format={fmtPct} />
                  <span className="ml-1 text-xl font-medium text-slate-400">th percentile</span>
                </p>
                <p className="mt-1 text-xs text-slate-500">0-100 rank against firm-years from the training period</p>
              </div>
              <div>
                <p className="label-eyebrow">Model score</p>
                <p className="font-mono text-3xl font-semibold tabular-nums text-slate-100" data-testid="fusion-score">
                  {r.fusion_score.toFixed(2)}
                </p>
                <p className="mt-1 text-xs text-slate-500">uncalibrated logit, not a probability</p>
              </div>
            </div>
            <p className="mt-5 text-xs leading-relaxed text-slate-400">
              High = top 5% of training-period fusion scores (the pre-specified alert budget), Medium = top 5-20%, Low = the rest. The base rate in the data is below 1%.
            </p>
          </div>
        </div>
        {r.warnings.length > 0 && (
          <ul className="mt-5 space-y-1 rounded-2xl bg-amber-500/10 p-4 text-xs text-amber-200 ring-1 ring-amber-400/30" aria-label="Input notes">
            {r.warnings.map((w) => (
              <li key={w}>&bull; {w}</li>
            ))}
          </ul>
        )}
      </Card>

      <Card eyebrow="Models" title="Model comparison" subtitle="Each model's score placed on the same percentile scale" delay={60}>
        <div className="grid gap-3 md:grid-cols-3">
          <ModelCard name="Financial" score={r.financial_score} pct={r.financial_percentile} note="Logistic regression on 49 financial features" />
          <ModelCard name="NLP (MD&A)" score={r.nlp_score} pct={r.nlp_percentile} note="TF-IDF word/bigram logistic regression" />
          <ModelCard name="Fusion" score={r.fusion_score} pct={r.fusion_percentile} note="Financial features + out-of-fold text score" />
        </div>
        <p className="mt-5 text-sm text-slate-300" data-testid="agreement">
          Financial and text models <strong className="text-white">{r.model_agreement.label}</strong>: {r.model_agreement.note}
        </p>
        <p className="mt-3 rounded-2xl bg-white/[0.04] p-4 text-xs leading-relaxed text-slate-400">
          Fusion combines financial and MD&amp;A signals. The research evaluation found only a small incremental gain over the financial baseline (test
          PR-AUC 0.0188 vs 0.0174), not robust in a later period and underpowered to confirm.
        </p>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card eyebrow="Why: numbers" title="Financial factors" subtitle="Contribution to the fusion score vs. an average training firm (coefficient x standardised value). Learned associations, not causes." delay={80}>
          <ul className="divide-y divide-white/10">
            {r.top_financial_factors.map((f) => (
              <Contribution key={f.feature} label={f.label} value={f.contribution} max={maxFin} detail={f.value === null ? undefined : `= ${Number(f.value.toPrecision(4))}`} />
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">Log-odds contributions; bar lengths scaled to the largest factor shown.</p>
        </Card>
        <Card eyebrow="Why: words" title="Textual signals" subtitle="Words and phrases in this MD&A with the largest weight in the text model (coefficient x TF-IDF). Associations, not evidence of wrongdoing." delay={140}>
          <ul className="divide-y divide-white/10">
            {r.top_text_signals.map((s) => (
              <Contribution key={s.term} label={`"${s.term}"`} value={s.contribution} max={maxTxt} />
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">
            Text contribution to the fusion score: <span className="font-mono">{sign(r.text_contribution_to_fusion)}</span>
          </p>
        </Card>
      </div>

      <Card eyebrow="Transparency" title="How this result was computed" subtitle="What the system actually did with your input" testId="trace">
        <ol className="grid gap-3 text-sm text-slate-300 md:grid-cols-2 lg:grid-cols-4">
          <li className="glass-tile p-4">
            <span className="font-semibold text-white">1. Financial features</span>
            <br />
            {t.financial_features_total - t.financial_features_imputed} of {t.financial_features_total} built from your items
            {t.financial_features_imputed > 0 && <>; {t.financial_features_imputed} filled with training medians</>}
            {t.financial_features_clipped > 0 && <>; {t.financial_features_clipped} clipped to the training range</>}.
          </li>
          <li className="glass-tile p-4">
            <span className="font-semibold text-white">2. Text features</span>
            <br />
            {t.text_characters.toLocaleString("en-US")} characters; {t.vocabulary_terms_matched.toLocaleString("en-US")} of {t.vocabulary_size.toLocaleString("en-US")} vocabulary terms found.
          </li>
          <li className="glass-tile p-4">
            <span className="font-semibold text-white">3. Models</span>
            <br />
            Financial, NLP and fusion logistic regressions, loaded once; nothing is retrained or stored.
          </li>
          <li className="glass-tile p-4">
            <span className="font-semibold text-white">4. Rank and explain</span>
            <br />
            Percentile vs. training-period scores in <span data-testid="timing">{r.timing_ms.toFixed(0)} ms</span>; model {r.model_version}.
          </li>
        </ol>
      </Card>
    </div>
  );
}
