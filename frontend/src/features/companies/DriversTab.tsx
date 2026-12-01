import { useState } from "react";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import { short, signed, tone } from "@/lib/format";
import type { DetailFactor, InvestigateResponse } from "@/lib/types";

const ORDER = ["Size", "Profitability", "Accruals", "Leverage", "Liquidity", "Growth", "Asset mix and activity", "Market and financing", "Composite score", "Inputs not supplied"];

const Flag = ({ children }: { children: string }) => <span className="rounded-full bg-amber-400/15 px-2 py-0.5 text-[11px] text-amber-200">{children}</span>;

function Factor({ f }: { f: DetailFactor }) {
  const flagOnly = f.value === null && !f.estimated; // a "not supplied" indicator has no value of its own
  const facts: [string, string][] = [
    ["Value used from inputs", f.estimated ? "not available" : short(f.value)],
    ["Standardised value", short(f.standardised_value)],
    ["Training median", short(f.training_median)],
    ["Training range (1st to 99th percentile)", f.training_low === null ? "-" : `${short(f.training_low)} to ${short(f.training_high)}`],
  ];
  return (
    <li>
      <details className="group">
        <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 py-2 text-sm">
          <span className="flex flex-wrap items-center gap-2 text-slate-200">
            {f.label}
            {f.estimated && <Flag>estimated</Flag>}
            {f.clipped && <Flag>clipped</Flag>}
          </span>
          <span className={`font-mono text-xs ${tone(f.contribution)}`}>
            {signed(f.contribution)} {f.contribution > 0 ? "raises" : "lowers"}
          </span>
        </summary>
        <dl className="mb-3 grid gap-x-6 gap-y-1 rounded-xl bg-black/30 p-3 text-xs sm:grid-cols-2">
          {!flagOnly &&
            facts.map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3">
                <dt className="text-slate-400">{k}</dt>
                <dd className="font-mono text-slate-200">{v}</dd>
              </div>
            ))}
          <p className="text-slate-400 sm:col-span-2">
            {flagOnly && "This part of the model only records that the input was missing."}
            {f.estimated && "The inputs do not give this value, so the training median was used."}
            {f.clipped && "The value is outside the training range and was moved to its edge before scoring."}
          </p>
        </dl>
      </details>
    </li>
  );
}

export default function DriversTab({ data }: { data: InvestigateResponse }) {
  const { investigation: inv, result } = data;
  const [open, setOpen] = useState<string[]>([]);
  const groups = ORDER.map((name) => {
    const factors = inv.factors.filter((f) => f.category === name);
    return { name, factors, total: factors.reduce((sum, f) => sum + f.contribution, 0) };
  }).filter((g) => g.factors.length > 0);
  const largest = Math.max(0.001, ...groups.map((g) => Math.abs(g.total)));
  const all = open.length === groups.length;

  return (
    <>
      <Card eyebrow="Financial contributors" title="What the numbers added" subtitle="Each factor's contribution to the fusion score against an average training firm. These are learned associations, not causes.">
        <div className="mb-2 flex justify-end">
          <button type="button" className={buttonClass("quiet", "sm")} onClick={() => setOpen(all ? [] : groups.map((g) => g.name))}>
            {all ? "Close all groups" : "Open all groups"}
          </button>
        </div>
        <ul className="divide-y divide-white/10">
          {groups.map((g) => {
            const shown = open.includes(g.name);
            return (
              <li key={g.name} data-testid={`group-${g.name}`}>
                <button type="button" aria-expanded={shown} onClick={() => setOpen(shown ? open.filter((n) => n !== g.name) : [...open, g.name])} className="grid w-full grid-cols-[1fr_auto] items-center gap-x-4 py-3 text-left sm:grid-cols-[14rem_1fr_6rem]">
                  <span className="text-sm font-semibold text-white">
                    <span aria-hidden className="mr-2 inline-block w-3 text-slate-400">{shown ? "−" : "+"}</span>
                    {g.name} <span className="font-normal text-slate-400">({g.factors.length})</span>
                  </span>
                  <span className="relative order-last col-span-2 mt-2 h-1.5 rounded-full bg-white/10 sm:order-none sm:col-span-1 sm:mt-0" aria-hidden>
                    <span className="absolute inset-y-0 left-1/2 w-px bg-white/30" />
                    <span className={`absolute inset-y-0 rounded-full ${g.total > 0 ? "bg-raise" : "bg-lower"}`} style={{ width: `${(Math.abs(g.total) / largest) * 50}%`, [g.total > 0 ? "left" : "right"]: "50%" }} />
                  </span>
                  <span className={`text-right font-mono text-sm ${tone(g.total)}`}>{signed(g.total)}</span>
                </button>
                {shown && <ul className="mb-2 divide-y divide-white/[0.06] pl-5">{g.factors.map((f) => <Factor key={f.feature} f={f} />)}</ul>}
              </li>
            );
          })}
        </ul>
        <p className="mt-3 text-xs text-slate-400">The groups are a reading aid chosen by theme; the model has none, and company size also shows up outside "Size".</p>
      </Card>

      <Card eyebrow="Text contributors" title="What the wording added" subtitle="Words and phrases with the largest weight in the text model for this MD&A. They are associations, not evidence of wrongdoing.">
        <ul className="grid gap-2 sm:grid-cols-2">
          {result.top_text_signals.map((s) => (
            <li key={s.term} className="glass-tile flex justify-between gap-3 px-4 py-2 text-sm">
              <span className="text-slate-200">"{s.term}"</span>
              <span className={`font-mono text-xs ${tone(s.contribution)}`}>{signed(s.contribution, 4)}</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-slate-400">
          Text-model units. Use Explore the evidence, above, to see where these words sit in the filing.
        </p>
      </Card>

      <Card eyebrow="Fusion" title="How the parts add up" subtitle="The fusion model is a logistic regression on the financial inputs plus the text model's score.">
        <table aria-label="How the fusion score adds up" className="w-full text-sm">
          <tbody className="divide-y divide-white/10">
            <tr>
              <th scope="row" className="py-2 text-slate-400 text-left font-normal">Intercept (starting point)</th>
              <td className="py-2 text-right font-mono text-slate-400">{signed(inv.reasons.intercept)}</td>
            </tr>
            <tr>
              <th scope="row" className="py-2 text-slate-200 text-left font-normal">All financial contributors</th>
              <td className="py-2 text-right font-mono">{signed(groups.reduce((sum, g) => sum + g.total, 0))}</td>
            </tr>
            <tr>
              <th scope="row" className="py-2 text-slate-200 text-left font-normal">MD&A text</th>
              <td className="py-2 text-right font-mono">{signed(result.text_contribution_to_fusion)}</td>
            </tr>
            <tr>
              <th scope="row" className="py-2 font-semibold text-white text-left font-normal">Fusion score</th>
              <td className="py-2 text-right font-mono font-semibold text-white">{signed(inv.reasons.fusion_score)}</td>
            </tr>
          </tbody>
        </table>
      </Card>
    </>
  );
}
