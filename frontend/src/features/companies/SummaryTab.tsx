import Card from "@/components/ui/Card";
import { fmtPct } from "@/lib/format";
import type { PredictResponse } from "@/lib/types";

/** A percentile positioned on 0-100. Only the fusion score has risk levels, so only it shows their limits. */
function ScoreBar({ name, percentile, score, bands = false }: { name: string; percentile: number; score: number; bands?: boolean }) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-sm font-semibold text-white">{name}</span>
        <span className="text-right">
          <span className="text-2xl font-light tabular-nums text-white">{fmtPct(percentile)}</span>
          <span className="ml-1 text-xs text-slate-400">th percentile</span>
          <span className="ml-3 font-mono text-xs text-slate-400">score {score.toFixed(2)}</span>
        </span>
      </div>
      <div className="relative mt-2 h-2 rounded-full bg-white/10" role="img" aria-label={`${name}: percentile ${fmtPct(percentile)}`}>
        <div className="h-full rounded-full bg-gradient-to-r from-brand-600 to-glow" style={{ width: `${Math.max(1, Math.min(100, percentile))}%` }} />
        {bands && (
          <>
            <span className="absolute -top-1 h-4 w-px bg-amber-300" style={{ left: "80%" }} title="Medium starts at 80" />
            <span className="absolute -top-1 h-4 w-px bg-red-300" style={{ left: "95%" }} title="High starts at 95" />
          </>
        )}
      </div>
    </div>
  );
}

export default function SummaryTab({ result }: { result: PredictResponse }) {
  return (
    <>
      <Card eyebrow="Rank" title="Where this filing stands" subtitle="Position among firm-years from the training period. Scores are logits, not probabilities.">
        <div className="space-y-5">
          <ScoreBar name="Fusion, numbers and text (stacked logistic regression)" percentile={result.fusion_percentile} score={result.fusion_score} bands />
          <ScoreBar name="Financial (logistic regression)" percentile={result.financial_percentile} score={result.financial_score} />
          <ScoreBar name="MD&A text (TF-IDF + logistic regression)" percentile={result.nlp_percentile} score={result.nlp_score} />
        </div>
        <p className="mt-4 text-xs text-slate-400">The marks on the fusion bar show where Medium (80) and High (95) begin.</p>
        <p className="mt-3 text-sm text-slate-300">
          Financial and text models <strong className="text-white">{result.model_agreement.label}</strong>: {result.model_agreement.note}
        </p>
      </Card>
      <Card eyebrow="Before you rely on it" title="Notes and limits">
        {result.warnings.length > 0 && (
          <ul className="mb-3 space-y-1 rounded-xl bg-amber-500/10 p-4 text-xs text-amber-200 ring-1 ring-amber-400/30" aria-label="Input notes">
            {result.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        )}
        <ul className="list-disc space-y-1 pl-5 text-sm leading-relaxed text-slate-300">
          {result.limitations.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      </Card>
    </>
  );
}
