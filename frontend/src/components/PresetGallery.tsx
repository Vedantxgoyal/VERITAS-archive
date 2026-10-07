import type { DemoCompany } from "../../demo";

interface Props {
  companies: DemoCompany[];
  activeId: string | null;
  disabled: boolean;
  disclaimer: string;
  realNote?: string;
  onPick: (c: DemoCompany) => void;
}

function CompanyCard({ c, index, active, disabled, onPick }: { c: DemoCompany; index: number; active: boolean; disabled: boolean; onPick: (c: DemoCompany) => void }) {
  return (
    <button
      role="listitem"
      type="button"
      disabled={disabled}
      onClick={() => onPick(c)}
      aria-pressed={active}
      style={{ animationDelay: `${Math.min(index, 12) * 45}ms` }}
      className={`animate-fade-up rounded-2xl border p-4 text-left transition duration-300 hover:-translate-y-1 hover:shadow-xl hover:shadow-black/30 disabled:opacity-60 ${
        active ? "border-indigo-400/70 bg-indigo-500/15 ring-2 ring-indigo-400/30" : "border-white/10 bg-white/[0.04] hover:border-indigo-300/40 hover:bg-white/[0.08]"
      }`}
    >
      <span className="block text-sm font-semibold text-white">{c.name.replace(" (synthetic)", "")}</span>
      <span className="mt-1 block text-xs leading-snug text-slate-400">{c.description}</span>
      <span className="mt-3 flex flex-wrap gap-1">
        {c.tags.map((t) => (
          <span key={t} className="rounded-full bg-white/10 px-2 py-0.5 text-[11px] text-slate-300">
            {t}
          </span>
        ))}
      </span>
    </button>
  );
}

function Group({ title, note, items, activeId, disabled, onPick }: { title: string; note?: string; items: DemoCompany[]; activeId: string | null; disabled: boolean; onPick: (c: DemoCompany) => void }) {
  if (items.length === 0) return null;
  return (
    <div className="mt-6">
      <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-300">
        {title} <span className="ml-1 font-normal normal-case text-slate-500">({items.length})</span>
      </h3>
      {note && <p className="mt-1 text-xs leading-relaxed text-sky-300">{note}</p>}
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4" role="list">
        {items.map((c, i) => (
          <CompanyCard key={c.id} c={c} index={i} active={activeId === c.id} disabled={disabled} onPick={onPick} />
        ))}
      </div>
    </div>
  );
}

export default function PresetGallery({ companies, activeId, disabled, disclaimer, realNote, onPick }: Props) {
  const real = companies.filter((c) => c.real);
  const fictional = companies.filter((c) => !c.real);
  return (
    <section aria-labelledby="demo-title" className="glass p-6 md:p-7">
      <p className="label-eyebrow mb-1">Step 1</p>
      <h2 id="demo-title" className="text-xl font-semibold tracking-tight text-white">
        Try an example company
      </h2>
      <p className="mt-1 max-w-2xl text-sm leading-relaxed text-slate-400">
        Click a company to fill the form and run the real models. You can then edit any value and analyze again.
      </p>
      <Group title="Real public companies" note={realNote} items={real} activeId={activeId} disabled={disabled} onPick={onPick} />
      <Group title="Fictional examples" items={fictional} activeId={activeId} disabled={disabled} onPick={onPick} />
      <p className="mt-5 text-xs leading-relaxed text-slate-500">{disclaimer}</p>
    </section>
  );
}
