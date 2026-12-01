import Card from "@/components/ui/Card";
import type { ModelResults } from "@/lib/types";
import ScrollArea from "@/components/ui/ScrollArea";

/** The options tried before each part of the model was fixed, as saved at the time. */
export default function Compared({ groups }: { groups: ModelResults["compared"] }) {
  if (groups.length === 0) return <Card title="Not available" subtitle="No saved tuning results were found." />;
  return (
    <>
      <p role="note" className="rounded-xl bg-amber-500/10 p-4 text-sm text-amber-200 ring-1 ring-amber-400/30">
        Validation results only (FY2002-2003). They were used to choose, so they are optimistic, and with so few known cases a small lead can be luck. No test result took part in any
        choice.
      </p>
      {groups.map((g) => {
        const top = Math.max(...g.options.map((o) => o.pr_auc)) || 1;
        const d = g.difference;
        return (
          <Card key={g.title} testId={`compared-${g.title}`} eyebrow={`${g.rows.toLocaleString("en-US")} firm-years, ${g.positives} known cases`} title={g.title} subtitle={g.rule}>
            <ScrollArea label={g.title}>
              <table aria-label={g.title} className="w-full text-sm">
                <thead className="text-xs text-slate-400">
                  <tr>
                    <th className="py-1 pr-3 text-left font-medium">Option</th>
                    <th className="py-1 pr-3 text-right font-medium">PR-AUC</th>
                    <th className="py-1 pr-3 text-left font-medium">Result</th>
                    <th className="w-1/3 py-1" aria-hidden />
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/10">
                  {g.options.map((o) => (
                    <tr key={o.name} className={o.chosen ? "bg-brand-500/10" : undefined}>
                      <td className="py-2 pr-3 text-slate-100">{o.name}</td>
                      <td className="py-2 pr-3 text-right font-mono text-white">{o.pr_auc.toFixed(4)}</td>
                      <td className="py-2 pr-3">
                        <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs ring-1 ${o.chosen ? "bg-brand-500/25 text-white ring-glow/50" : "text-slate-400 ring-white/15"}`}>
                          {o.chosen ? "Chosen" : "Not chosen"}
                        </span>
                      </td>
                      <td className="py-2" aria-hidden>
                        <span className={`block h-1.5 rounded-full ${o.chosen ? "bg-glow" : "bg-white/25"}`} style={{ width: `${(o.pr_auc / top) * 100}%` }} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollArea>
            {d && (
              <p className="mt-3 text-sm text-slate-300">
                {d.label}:{" "}
                <span className="font-mono text-white">
                  {d.delta >= 0 ? "+" : ""}
                  {d.delta.toFixed(4)} [{d.ci95[0].toFixed(4)}, {d.ci95[1].toFixed(4)}]
                </span>
                . {d.ci95[0] <= 0 ? "The interval includes zero, so the gain was not established and the simpler model was kept." : "The whole interval is above zero."}
              </p>
            )}
          </Card>
        );
      })}
    </>
  );
}
