import { fmtPct } from "@/lib/format";
const CX = 150;
const CY = 140;
const R = 110;

// Percentile 0..100 maps to a half circle from the left (0) over the top to the right (100).
const point = (pct: number, r: number) => {
  const a = Math.PI * (1 - pct / 100);
  return [CX + r * Math.cos(a), CY - r * Math.sin(a)] as const;
};

const arc = (from: number, to: number) => {
  const [x1, y1] = point(from, R);
  const [x2, y2] = point(to, R);
  return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${R} ${R} 0 0 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
};

const BANDS = [
  { from: 0, to: 80, color: "#34d399", name: "Low" },
  { from: 80, to: 95, color: "#fbbf24", name: "Medium" },
  { from: 95, to: 100, color: "#f87171", name: "High" },
];

export default function Gauge({ percentile, level, neutral = false }: { percentile: number; level: string; neutral?: boolean }) {
  const p = Math.max(0, Math.min(100, percentile));
  const [nx, ny] = point(p, R - 22);
  const [mx, my] = point(p, R);
  return (
    <svg viewBox="0 0 300 175" className="w-full max-w-xs" role="img" aria-label={neutral ? `Rank gauge: ${fmtPct(p)}th percentile` : `Risk gauge: ${fmtPct(p)}th percentile, ${level} risk`}>
      {BANDS.map((b) => (
        <path key={b.name} d={arc(b.from + 0.4, b.to - 0.4)} fill="none" stroke={neutral ? "#475569" : b.color} strokeWidth="16" strokeLinecap="butt" />
      ))}
      <line x1={CX} y1={CY} x2={nx} y2={ny} stroke="#e2e8f0" strokeWidth="3" strokeLinecap="round" />
      <circle cx={CX} cy={CY} r="7" fill="#e2e8f0" />
      <circle cx={mx} cy={my} r="9" fill="#0f172a" stroke="#e2e8f0" strokeWidth="3" />
      <text x="40" y="168" fontSize="10" fill="#94a3b8" textAnchor="middle">0</text>
      <text x="150" y="30" fontSize="10" fill="#94a3b8" textAnchor="middle">50</text>
      <text x="260" y="168" fontSize="10" fill="#94a3b8" textAnchor="middle">100</text>
    </svg>
  );
}
