interface Props {
  value: string;
  error?: string;
  onChange: (value: string) => void;
  disabled: boolean;
}

export default function MdaInput({ value, error, onChange, disabled }: Props) {
  return (
    <section className="flex h-full flex-col rounded-2xl border border-slate-800 bg-slate-900 shadow-lg shadow-black/20" aria-labelledby="mda-title">
      <header className="border-b border-slate-800 px-6 py-4">
        <h2 id="mda-title" className="text-lg font-semibold text-slate-100">
          2. Management Discussion &amp; Analysis
        </h2>
        <p className="text-xs text-slate-400">Item 7 of the annual report. A typical filing has about 40,000 characters; very short text gives a less reliable text score.</p>
      </header>
      <div className="flex flex-1 flex-col p-6">
        <textarea
          aria-label="Management Discussion & Analysis"
          aria-invalid={error ? true : undefined}
          className={`min-h-[22rem] w-full flex-1 resize-y rounded-xl border p-3 text-sm leading-relaxed focus:outline-none focus:ring-2 ${
            error ? "border-red-500 bg-red-950/40 text-slate-100 focus:ring-red-500/40" : "border-slate-700 bg-slate-950 text-slate-100 focus:ring-indigo-500/40"
          }`}
          placeholder="Paste Item 7 / MD&A text here..."
          value={value}
          disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
        />
        <div className="mt-1 flex justify-between text-xs">
          <span className="text-red-400">{error}</span>
          <span className="text-slate-400" data-testid="char-count">
            {value.length.toLocaleString("en-US")} characters
          </span>
        </div>
      </div>
    </section>
  );
}
