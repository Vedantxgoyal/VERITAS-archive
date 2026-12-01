import { short } from "@/lib/format";
import ScrollArea from "@/components/ui/ScrollArea";

export interface Point {
  id: string;
  x: number;
  y: number;
  label: string;
  color: string;
  letter?: string;
  hollow?: boolean;
}

const W = 720;
const H = 380;
const M = { l: 66, r: 20, t: 16, b: 48 };

/** Ticks and a 0..1 position for one axis; logarithmic axes need positive values, and a fixed range is used as given. */
function scale(values: number[], log: boolean, fixed?: [number, number]) {
  const f = log ? Math.log10 : (v: number) => v;
  let low = Math.min(...values.map(f));
  let high = Math.max(...values.map(f));
  if (fixed) [low, high] = fixed;
  else {
    const pad = (high - low) * 0.08 || Math.abs(high) * 0.1 || 1;
    low -= pad;
    high += pad;
  }
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => {
    const v = low + t * (high - low);
    return log ? 10 ** v : v;
  });
  return { at: (v: number) => (f(v) - low) / (high - low), ticks };
}

interface Props {
  points: Point[];
  xLabel: string;
  yLabel: string;
  xLog?: boolean;
  /** Set for measures with natural limits, such as percentiles. */
  xRange?: [number, number];
  yRange?: [number, number];
  onSelect?: (id: string) => void;
}

export default function ScatterPlot({ points, xLabel, yLabel, xLog = false, xRange, yRange, onSelect }: Props) {
  if (points.length === 0) return <p className="text-sm text-slate-300">No company has both values.</p>;
  const log = xLog && points.every((p) => p.x > 0);
  const sx = scale(points.map((p) => p.x), log, xRange);
  const sy = scale(points.map((p) => p.y), false, yRange);
  const x = (v: number) => M.l + sx.at(v) * (W - M.l - M.r);
  const y = (v: number) => H - M.b - sy.at(v) * (H - M.t - M.b);
  return (
    <ScrollArea label={`${yLabel} against ${xLabel}, chart`}>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[32rem]" role="group" aria-label={`${yLabel} against ${xLabel}`}>
        {sy.ticks.map((t) => (
          <g key={`y${t}`}>
            <line x1={M.l} x2={W - M.r} y1={y(t)} y2={y(t)} stroke="rgba(255,255,255,0.08)" />
            <text x={M.l - 8} y={y(t) + 3} fontSize="10" fill="#94a3b8" textAnchor="end">{short(t)}</text>
          </g>
        ))}
        {sx.ticks.map((t) => (
          <text key={`x${t}`} x={x(t)} y={H - M.b + 18} fontSize="10" fill="#94a3b8" textAnchor="middle">{short(t)}</text>
        ))}
        <text x={(W + M.l - M.r) / 2} y={H - 8} fontSize="11" fill="#cbd5e1" textAnchor="middle">{xLabel}{log ? " (log scale)" : ""}</text>
        <text x={14} y={(H - M.b + M.t) / 2} fontSize="11" fill="#cbd5e1" textAnchor="middle" transform={`rotate(-90 14 ${(H - M.b + M.t) / 2})`}>{yLabel}</text>
        {points.map((p) => {
          const description = `${p.label}: ${xLabel} ${short(p.x)}, ${yLabel} ${short(p.y)}`;
          return (
            <g
              key={p.id}
              data-point={p.id}
              role={onSelect ? "button" : "img"}
              tabIndex={onSelect ? 0 : undefined}
              aria-label={description}
              className={onSelect ? "cursor-pointer" : undefined}
              onClick={() => onSelect?.(p.id)}
              onKeyDown={(e) => {
                if (onSelect && (e.key === "Enter" || e.key === " ")) {
                  e.preventDefault();
                  onSelect(p.id);
                }
              }}
            >
              <title>{description}</title>
              <circle cx={x(p.x)} cy={y(p.y)} r={p.letter ? 10 : 6} fill={p.hollow ? "#080a0f" : p.color} stroke={p.color} strokeWidth="2" />
              {p.letter && (
                <text x={x(p.x)} y={y(p.y) + 3.5} fontSize="10" fontWeight="700" fill={p.hollow ? p.color : "#000"} textAnchor="middle">{p.letter}</text>
              )}
            </g>
          );
        })}
      </svg>
    </ScrollArea>
  );
}
