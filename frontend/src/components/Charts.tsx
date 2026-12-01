import type { RelBin } from "@/lib/types";

export const MODEL_STYLE: Record<string, { label: string; color: string }> = {
  financial: { label: "Financial (logistic regression)", color: "#1677ff" },
  nlp: { label: "Text (TF-IDF + logistic regression)", color: "#b3b1e6" },
  fusion: { label: "Fusion (stacked logistic regression)", color: "#00d4ff" },
};

const W = 440;
const H = 330;
const M = { l: 54, r: 18, t: 16, b: 46 };
const PW = W - M.l - M.r;
const PH = H - M.t - M.b;

const niceMax = (v: number) => {
  if (v <= 0) return 0.01;
  const mag = Math.pow(10, Math.floor(Math.log10(v)));
  const n = v / mag;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * mag;
};

const pct = (v: number, d = 1) => `${(v * 100).toFixed(d)}%`;

function Axes({ xTicks, yTicks, xLabel, yLabel, fx, fy }: { xTicks: number[]; yTicks: number[]; xLabel: string; yLabel: string; fx: (v: number) => number; fy: (v: number) => number }) {
  return (
    <g>
      {yTicks.map((t) => (
        <g key={`y${t}`}>
          <line x1={M.l} x2={W - M.r} y1={fy(t)} y2={fy(t)} stroke="rgba(255,255,255,0.08)" />
          <text x={M.l - 8} y={fy(t) + 4} fontSize="10" fill="#94a3b8" textAnchor="end">{pct(t, t < 0.1 && t > 0 ? 1 : 0)}</text>
        </g>
      ))}
      {xTicks.map((t) => (
        <text key={`x${t}`} x={fx(t)} y={H - M.b + 16} fontSize="10" fill="#94a3b8" textAnchor="middle">{pct(t, t < 0.1 && t > 0 ? 1 : 0)}</text>
      ))}
      <line x1={M.l} x2={W - M.r} y1={H - M.b} y2={H - M.b} stroke="rgba(255,255,255,0.25)" />
      <line x1={M.l} x2={M.l} y1={M.t} y2={H - M.b} stroke="rgba(255,255,255,0.25)" />
      <text x={M.l + PW / 2} y={H - 6} fontSize="11" fill="#cbd5e1" textAnchor="middle">{xLabel}</text>
      <text x={14} y={M.t + PH / 2} fontSize="11" fill="#cbd5e1" textAnchor="middle" transform={`rotate(-90 14 ${M.t + PH / 2})`}>{yLabel}</text>
    </g>
  );
}

/** Predicted probability vs. what actually happened, per equal-sized group of filings. */
export function ReliabilityChart({ bins, color, label }: { bins: RelBin[]; color: string; label: string }) {
  const top = niceMax(Math.max(...bins.map((b) => Math.max(b.mean_predicted, b.ci95[1])), 0.001));
  const fx = (v: number) => M.l + (v / top) * PW;
  const fy = (v: number) => M.t + PH - (Math.min(v, top) / top) * PH;
  const ticks = [0, top / 4, top / 2, (3 * top) / 4, top];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Reliability chart for ${label}`}>
      <Axes xTicks={ticks} yTicks={ticks} xLabel="Predicted chance (what the model said)" yLabel="Observed rate (what happened)" fx={fx} fy={fy} />
      <line x1={fx(0)} y1={fy(0)} x2={fx(top)} y2={fy(top)} stroke="#64748b" strokeDasharray="5 5" />
      <text x={fx(top) - 6} y={fy(top) + 14} fontSize="10" fill="#94a3b8" textAnchor="end">perfect calibration</text>
      <polyline fill="none" stroke={color} strokeOpacity="0.7" strokeWidth="2" points={bins.map((b) => `${fx(b.mean_predicted)},${fy(b.observed_rate)}`).join(" ")} />
      {bins.map((b, i) => (
        <g key={i}>
          <line x1={fx(b.mean_predicted)} x2={fx(b.mean_predicted)} y1={fy(b.ci95[0])} y2={fy(b.ci95[1])} stroke={color} strokeOpacity="0.45" strokeWidth="2" />
          <circle cx={fx(b.mean_predicted)} cy={fy(b.observed_rate)} r="5" fill={color} stroke="#0b1020" strokeWidth="1.5">
            <title>{`${b.n.toLocaleString("en-US")} filings, ${b.positives} known cases. Predicted ${pct(b.mean_predicted, 2)}, observed ${pct(b.observed_rate, 2)}`}</title>
          </circle>
        </g>
      ))}
    </svg>
  );
}

/** Share of all known cases found as more of the highest-scored filings are flagged. */
export function GainChart({ fractions, models, budget = 0.05 }: { fractions: number[]; models: Record<string, number[]>; budget?: number }) {
  const fx = (v: number) => M.l + v * PW;
  const fy = (v: number) => M.t + PH - v * PH;
  const ticks = [0, 0.25, 0.5, 0.75, 1];
  const line = (ys: number[]) => [`${fx(0)},${fy(0)}`, ...fractions.map((f, i) => `${fx(f)},${fy(ys[i])}`)].join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Gain chart: share of known cases found versus share of filings flagged">
      <Axes xTicks={ticks} yTicks={ticks} xLabel="Share of filings flagged (highest scores first)" yLabel="Share of known cases found" fx={fx} fy={fy} />
      <line x1={fx(0)} y1={fy(0)} x2={fx(1)} y2={fy(1)} stroke="#64748b" strokeDasharray="5 5" />
      <text x={fx(0.62)} y={fy(0.56)} fontSize="10" fill="#94a3b8" transform={`rotate(-34 ${fx(0.62)} ${fy(0.56)})`}>random guessing</text>
      <line x1={fx(budget)} x2={fx(budget)} y1={M.t} y2={H - M.b} stroke="#fbbf24" strokeOpacity="0.6" strokeDasharray="3 4" />
      <text x={fx(budget) + 5} y={M.t + 12} fontSize="10" fill="#fbbf24">5% alert budget</text>
      {Object.entries(models).map(([m, ys]) => (
        <polyline key={m} fill="none" stroke={MODEL_STYLE[m].color} strokeWidth="2.4" strokeLinejoin="round" points={line(ys)} />
      ))}
    </svg>
  );
}

export function Legend({ keys }: { keys: string[] }) {
  return (
    <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate-300">
      {keys.map((k) => (
        <span key={k} className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full" style={{ background: MODEL_STYLE[k].color }} />
          {MODEL_STYLE[k].label}
        </span>
      ))}
    </div>
  );
}

/** One value as a bar, with its number. */
export function MiniBar({ value, max, color = "bg-brand-400", format }: { value: number; max: number; color?: string; format: (v: number) => string }) {
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-white/10">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${max > 0 ? Math.min(100, (value / max) * 100) : 0}%` }} />
      </div>
      <span className="w-14 text-right tabular-nums text-slate-200">{format(value)}</span>
    </div>
  );
}

/** A horizontal stacked bar split into labelled parts. */
export function StackedBar({ parts }: { parts: { label: string; value: number; color: string }[] }) {
  const total = parts.reduce((a, p) => a + p.value, 0) || 1;
  return (
    <div>
      <div className="flex h-5 w-full overflow-hidden rounded-full bg-white/10" role="img" aria-label={parts.map((p) => `${p.label} ${p.value}`).join(", ")}>
        {parts.map((p) => (
          <div key={p.label} className="h-full transition-[width] duration-700" style={{ width: `${(p.value / total) * 100}%`, background: p.color }} title={`${p.label}: ${p.value}`} />
        ))}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-300">
        {parts.map((p) => (
          <span key={p.label} className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: p.color }} />
            {p.label}: <strong className="text-white">{p.value}</strong>
          </span>
        ))}
      </div>
    </div>
  );
}
