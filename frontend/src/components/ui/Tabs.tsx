import type { KeyboardEvent } from "react";

interface Props<T extends string> {
  label: string;
  tabs: [T, string][];
  value: T;
  onChange: (value: T) => void;
  /** id of the panel the tabs control */
  panelId: string;
}

/** A tab list with arrow, Home and End keys. */
export default function Tabs<T extends string>({ label, tabs, value, onChange, panelId }: Props<T>) {
  const keys = (e: KeyboardEvent<HTMLDivElement>) => {
    const at = tabs.findIndex(([id]) => id === value);
    const next = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    const index = (next + tabs.length) % tabs.length;
    onChange(tabs[index][0]);
    e.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]')[index]?.focus();
  };
  return (
    <div role="tablist" aria-label={label} onKeyDown={keys} className="flex gap-1 overflow-x-auto overflow-y-hidden border-b border-white/10">
      {tabs.map(([id, text]) => (
        <button
          key={id}
          id={`tab-${id}`}
          type="button"
          role="tab"
          aria-selected={value === id}
          aria-controls={panelId}
          tabIndex={value === id ? 0 : -1}
          onClick={() => onChange(id)}
          className={`whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-semibold transition ${
            value === id ? "border-glow text-white" : "border-transparent text-slate-400 hover:text-white"
          }`}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
