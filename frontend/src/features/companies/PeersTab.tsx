import Card from "@/components/ui/Card";
import { short } from "@/lib/format";
import type { Investigation } from "@/lib/types";

export default function PeersTab({ peers }: { peers: Investigation["peers"] }) {
  return (
    <Card testId="peers" eyebrow="Peers" title="Compared with similar companies" subtitle={peers.definition}>
      {!peers.available ? (
        <p className="text-sm text-slate-300">No peer comparison: {peers.reason}</p>
      ) : (
        <>
          <p className="mb-4 text-sm text-slate-200">
            <strong className="text-white">{peers.peers}</strong> peers in FY{peers.fiscal_year}. The bar shows the share of peers at or below this company's value; a high
            position is neither good nor bad by itself.
          </p>
          <ul className="space-y-4">
            {peers.features.map((f) => (
              <li key={f.feature}>
                <div className="flex flex-wrap items-baseline justify-between gap-x-4 text-sm">
                  <span className="font-semibold text-white">{f.label}</span>
                  <span className="font-mono text-xs text-slate-300">
                    company {short(f.value)} · peer median {short(f.peer_median)} · {f.peers_with_value} with a value, {f.peers_missing} missing
                  </span>
                </div>
                {f.percentile === null ? (
                  <p className="mt-1 text-xs text-slate-400">Too few peers have this value to rank it.</p>
                ) : (
                  <div className="mt-2 flex items-center gap-3">
                    <div className="relative h-1.5 flex-1 rounded-full bg-white/10" role="img" aria-label={`${f.label}: peer percentile ${Math.round(f.percentile)}`}>
                      <span className="absolute -top-1 left-1/2 h-3.5 w-px bg-white/40" title="Middle of the peers" />
                      <span className="absolute -top-[3px] h-3 w-3 -translate-x-1/2 rounded-full bg-glow" style={{ left: `${f.percentile}%` }} />
                    </div>
                    <span className="w-10 text-right font-mono text-xs text-white">{Math.round(f.percentile)}</span>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}
