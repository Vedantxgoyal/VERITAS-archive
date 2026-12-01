import Card from "@/components/ui/Card";
import type { Comparison } from "@/lib/types";
import { Key, shortName } from "./series";
import ScrollArea from "@/components/ui/ScrollArea";

/** How peers are chosen, how many each company has, and what cannot be compared. Always visible. */
export default function PeerMethod({ data }: { data: Comparison }) {
  const mixed = new Set(data.companies.map((c) => c.real)).size > 1;
  const years = new Set(data.companies.map((c) => c.fiscal_year)).size > 1;
  return (
    <Card testId="peer-method" eyebrow="Method" title="Peer groups" subtitle={data.companies[0]?.peers.definition}>
      {(mixed || years) && (
        <p role="note" className="mb-3 rounded-xl bg-amber-500/10 p-3 text-sm text-amber-200 ring-1 ring-amber-400/30">
          {mixed && "Real and fictional companies are mixed: they are not comparable. "}
          {years && !mixed && "These filings are from different fiscal years, so differences may reflect the year as much as the company."}
        </p>
      )}
      <ScrollArea label="Peer groups used">
        <table aria-label="Peer groups used" className="w-full text-sm">
          <thead className="text-left text-xs text-slate-400">
            <tr>
              <th className="py-1 pr-3 font-medium">Company</th>
              <th className="py-1 pr-3 font-medium">Year</th>
              <th className="py-1 pr-3 text-right font-medium">Peers</th>
              <th className="py-1 font-medium">Industry</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/10">
            {data.companies.map((c, i) => (
              <tr key={c.id}>
                <td className="py-2 pr-3">
                  <span className="flex items-center gap-2 text-white">
                    <Key position={i} />
                    {shortName(c.name)}
                  </span>
                </td>
                <td className="py-2 pr-3 font-mono text-slate-300">{c.fiscal_year ?? "unknown"}</td>
                <td className="py-2 pr-3 text-right font-mono text-slate-200">{c.peers.available ? c.peers.peers : "none"}</td>
                <td className="py-2 text-slate-400">
                  Not available
                  {!c.peers.available && <span className="block text-xs text-amber-200">{c.peers.reason}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollArea>
      <ul className="mt-3 list-disc space-y-1 pl-5 text-xs leading-relaxed text-slate-400">
        {data.notes.map((n) => (
          <li key={n}>{n}</li>
        ))}
      </ul>
    </Card>
  );
}
