import type { DemoCompany } from "../../demo";

interface Props {
  companies: DemoCompany[];
  activeId: string | null;
  disabled: boolean;
  disclaimer: string;
  realNote?: string;
  onPick: (c: DemoCompany) => void;
  onCompareAll: () => void;
  comparing: string | null;
}

export default function PresetGallery({ companies, activeId, disabled, disclaimer, realNote, onPick, onCompareAll, comparing }: Props) {
  const real = companies.filter((c) => c.real);
  const fictional = companies.filter((c) => !c.real);
  return (
    <section aria-labelledby="demo-title" className="rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-lg shadow-black/20">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="demo-title" className="text-lg font-semibold text-slate-100">
            Try an example company
          </h2>
          <p className="mt-0.5 max-w-2xl text-sm text-slate-400">
            Click a company to fill the form and run the real models. You can then edit any value and analyze again.
          </p>
        </div>
        <button
          type="button"
          onClick={onCompareAll}
          disabled={disabled || companies.length === 0}
          className="rounded-lg border border-indigo-500/40 bg-indigo-500/10 px-4 py-2 text-sm font-semibold text-indigo-300 transition hover:bg-indigo-500/20 disabled:opacity-50"
        >
          {comparing ?? `Compare all ${companies.length}`}
        </button>
      </div>
      {/* real filings are listed first, only when the local data file exists */}
      {real.length > 0 && (
        <>
      <h3 className="mt-5 text-sm font-semibold uppercase tracking-wide text-slate-300">Real public companies</h3>
      {realNote && <p className="mt-1 text-xs text-sky-300">{realNote}</p>}
      <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" role="list">
        {real.map((c) => (
          <button
            key={c.id}
            role="listitem"
            type="button"
            disabled={disabled}
            onClick={() => onPick(c)}
            aria-pressed={activeId === c.id}
            className={`rounded-xl border p-4 text-left transition disabled:opacity-60 ${
              activeId === c.id ? "border-indigo-400 bg-indigo-500/10 ring-2 ring-indigo-500/30" : "border-slate-800 bg-slate-900 hover:border-indigo-400 hover:bg-slate-800"
            }`}
          >
            <span className="block text-sm font-semibold text-slate-100">{c.name.replace(" (synthetic)", "")}</span>
            <span className="mt-1 block text-xs leading-snug text-slate-400">{c.description}</span>
            <span className="mt-2 flex flex-wrap gap-1">
              {c.tags.map((t) => (
                <span key={t} className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] text-slate-400">
                  {t}
                </span>
              ))}
            </span>
          </button>
        ))}
      </div>
        </>
      )}
      <h3 className="mt-5 text-sm font-semibold uppercase tracking-wide text-slate-300">Fictional examples</h3>
      <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" role="list">
        {fictional.map((c) => (
          <button
            key={c.id}
            role="listitem"
            type="button"
            disabled={disabled}
            onClick={() => onPick(c)}
            aria-pressed={activeId === c.id}
            className={`rounded-xl border p-4 text-left transition disabled:opacity-60 ${
              activeId === c.id ? "border-indigo-400 bg-indigo-500/10 ring-2 ring-indigo-500/30" : "border-slate-800 bg-slate-900 hover:border-indigo-400 hover:bg-slate-800"
            }`}
          >
            <span className="block text-sm font-semibold text-slate-100">{c.name.replace(" (synthetic)", "")}</span>
            <span className="mt-1 block text-xs leading-snug text-slate-400">{c.description}</span>
            <span className="mt-2 flex flex-wrap gap-1">
              {c.tags.map((t) => (
                <span key={t} className="rounded-full bg-slate-800 px-2 py-0.5 text-[11px] text-slate-400">
                  {t}
                </span>
              ))}
            </span>
          </button>
        ))}
      </div>
      <p className="mt-3 text-xs text-slate-400">{disclaimer}</p>
    </section>
  );
}
