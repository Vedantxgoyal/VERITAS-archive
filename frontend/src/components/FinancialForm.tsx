import { FIELD_GROUPS, RATIO_FIELDS, type Draft, type Problems } from "@/lib/payload";

interface Props {
  current: Draft;
  previous: Draft;
  ratios: Draft;
  problems: Problems;
  onChange: (scope: "current" | "previous" | "ratio", key: string, value: string) => void;
  disabled: boolean;
}

function Cell({ id, value, error, onChange, disabled, label }: { id: string; value: string; error?: string; onChange: (v: string) => void; disabled: boolean; label: string }) {
  return (
    <div>
      <input
        id={id}
        aria-label={label}
        aria-invalid={error ? true : undefined}
        inputMode="decimal"
        className={`w-full rounded-lg border px-2.5 py-1.5 text-right font-mono text-sm tabular-nums focus:outline-none focus:ring-2 ${
          error ? "border-red-500 bg-red-950/40 text-slate-100 focus:ring-red-500/40" : "border-slate-700 bg-slate-950 text-slate-100 focus:ring-indigo-500/40"
        }`}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        placeholder="-"
      />
      {error && <p className="mt-0.5 text-xs text-red-400">{error}</p>}
    </div>
  );
}

export default function FinancialForm({ current, previous, ratios, problems, onChange, disabled }: Props) {
  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900 shadow-lg shadow-black/20" aria-labelledby="fin-title">
      <header className="border-b border-slate-800 px-6 py-4">
        <h2 id="fin-title" className="text-lg font-semibold text-slate-100">
          1. Financial information
        </h2>
        <p className="text-xs text-slate-400">
          US$ millions (share price in US$). Total assets is required. Leave other cells blank if unknown: they are replaced by training-period
          medians. The previous-year column enables the growth and index features.
        </p>
      </header>
      <div className="divide-y divide-slate-800">
        {FIELD_GROUPS.map((group) => (
          <details key={group.title} open={group.open} className="group px-6 py-2.5">
            <summary className="cursor-pointer select-none py-1 text-sm font-semibold text-slate-300">{group.title}</summary>
            {group.hint && <p className="mb-1 text-xs text-slate-400">{group.hint}</p>}
            <table className="mt-1 w-full text-sm">
              <thead>
                <tr className="text-xs uppercase tracking-wide text-slate-400">
                  <th className="w-1/2 py-1 text-left font-medium">Item</th>
                  <th className="w-1/4 py-1 pr-1 text-right font-medium">Current year</th>
                  <th className="w-1/4 py-1 pl-1 text-right font-medium">Previous year</th>
                </tr>
              </thead>
              <tbody>
                {group.fields.map((f) => (
                  <tr key={f.key} className="align-top">
                    <td className="py-1 pr-2">
                      <label htmlFor={`current-${f.key}`} className="text-slate-300">
                        {f.label}
                        {f.key === "at" && <span className="text-red-400"> *</span>}
                      </label>
                      <span className="ml-1 font-mono text-xs text-slate-400">{f.key}</span>
                    </td>
                    <td className="py-1 pr-1">
                      <Cell id={`current-${f.key}`} label={`${f.label} (current year)`} value={current[f.key] ?? ""} error={problems.fields[`current.${f.key}`]} disabled={disabled} onChange={(v) => onChange("current", f.key, v)} />
                    </td>
                    <td className="py-1 pl-1">
                      <Cell id={`previous-${f.key}`} label={`${f.label} (previous year)`} value={previous[f.key] ?? ""} error={problems.fields[`previous.${f.key}`]} disabled={disabled} onChange={(v) => onChange("previous", f.key, v)} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        ))}
        <details className="group px-6 py-2.5" open={Object.keys(ratios).length > 0}>
          <summary className="cursor-pointer select-none py-1 text-sm font-semibold text-slate-300">Pre-computed ratios (optional)</summary>
          <p className="mb-1 text-xs text-slate-400">
            Ratios the model uses that need data beyond the items above. Blank ones are replaced by training medians; some examples fill these in.
          </p>
          <table className="mt-1 w-full text-sm">
            <tbody>
              {RATIO_FIELDS.map((f) => (
                <tr key={f.key} className="align-top">
                  <td className="w-3/4 py-1 pr-2">
                    <label htmlFor={`ratio-${f.key}`} className="text-slate-300">{f.label}</label>
                    <span className="ml-1 font-mono text-xs text-slate-500">{f.key}</span>
                  </td>
                  <td className="w-1/4 py-1">
                    <Cell id={`ratio-${f.key}`} label={`${f.label} (ratio)`} value={ratios[f.key] ?? ""} error={problems.fields[`ratio.${f.key}`]} disabled={disabled} onChange={(v) => onChange("ratio", f.key, v)} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </div>
    </section>
  );
}
