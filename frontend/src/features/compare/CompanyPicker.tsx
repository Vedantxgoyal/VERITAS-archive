import { useState } from "react";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import type { CompanyRow } from "@/lib/types";
import { Key, MAX_COMPANIES, shortName } from "./series";

interface Props {
  companies: CompanyRow[];
  chosen: string[];
  onChange: (ids: string[]) => void;
}

/** Search for companies and add up to six. The chosen ones keep their order, colour and letter. */
export default function CompanyPicker({ companies, chosen, onChange }: Props) {
  const [query, setQuery] = useState("");
  const full = chosen.length >= MAX_COMPANIES;
  const text = query.trim().toLowerCase();
  const matches = text ? companies.filter((c) => !chosen.includes(c.id) && c.name.toLowerCase().includes(text)).slice(0, 8) : [];
  return (
    <Card testId="company-picker">
      <div className="flex flex-wrap items-center gap-2">
        {chosen.map((id, i) => (
          <span key={id} className="glass-tile flex items-center gap-2 py-1.5 pl-2 pr-1 text-sm text-white">
            <Key position={i} />
            {shortName(companies.find((c) => c.id === id)?.name ?? id)}
            <button type="button" aria-label={`Remove ${shortName(companies.find((c) => c.id === id)?.name ?? id)}`} onClick={() => onChange(chosen.filter((c) => c !== id))} className="min-h-6 min-w-6 rounded-full px-2 text-slate-400 hover:bg-white/10 hover:text-white">
              ×
            </button>
          </span>
        ))}
        {chosen.length > 0 && (
          <button type="button" className={buttonClass("quiet", "sm")} onClick={() => onChange([])}>
            Clear
          </button>
        )}
        <span role="status" className="ml-auto text-xs text-slate-400">
          {chosen.length} of {MAX_COMPANIES} chosen{chosen.length < 2 ? "; choose at least 2" : ""}
        </span>
      </div>
      <input
        type="search"
        aria-label="Add a company to compare"
        placeholder={full ? "Remove a company to add another" : "Type a name to add a company"}
        disabled={full}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="mt-3 w-full max-w-md rounded-full border border-white/10 bg-black/40 px-5 py-2.5 text-sm text-ink placeholder:text-slate-400 disabled:opacity-60"
      />
      {text && !full && (
        <ul className="mt-2 flex flex-wrap gap-2" aria-label="Matching companies">
          {matches.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                disabled={c.risk_level === null}
                title={c.unscored_reason ?? undefined}
                onClick={() => {
                  onChange([...chosen, c.id]);
                  setQuery("");
                }}
                className="rounded-full px-3 py-1.5 text-sm text-slate-100 ring-1 ring-white/15 hover:bg-white/10 disabled:opacity-50"
              >
                + {shortName(c.name)} <span className="text-xs text-slate-400">{c.real ? `FY${c.fiscal_year}` : "fictional"}</span>
              </button>
            </li>
          ))}
          {matches.length === 0 && <li className="text-sm text-slate-400">No other company matches.</li>}
        </ul>
      )}
    </Card>
  );
}
