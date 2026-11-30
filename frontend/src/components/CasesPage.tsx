import { useCallback, useEffect, useState } from "react";
import { deleteCase, fetchCase, fetchCases, messageOf, updateCase } from "@/api/client";
import { fmtPct } from "@/lib/format";
import type { CaseStatus, CaseSummary, SavedCase } from "@/lib/types";
import { Card } from "./ResultsDashboard";

export const STATUS_LABEL: Record<CaseStatus, string> = { open: "Open", in_review: "In review", closed: "Closed" };
const FIELD = "mt-1 w-full rounded-xl border border-white/10 bg-black/30 p-3 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-indigo-500/40 disabled:opacity-60";
const when = (iso: string) => iso.slice(0, 16).replace("T", " ") + " UTC";
const BUTTON = "rounded-xl px-4 py-2 text-sm font-semibold ring-1 transition disabled:cursor-not-allowed disabled:opacity-50";
const PRIMARY = `${BUTTON} bg-indigo-500/80 text-white ring-indigo-300/40 hover:bg-indigo-500`;
const QUIET = `${BUTTON} text-slate-200 ring-white/15 hover:bg-white/5`;

function Detail({ saved, onChanged, onDeleted, onOpen }: { saved: SavedCase; onChanged: (c: SavedCase) => void; onDeleted: () => void; onOpen: (c: SavedCase) => void }) {
  const [title, setTitle] = useState(saved.title);
  const [notes, setNotes] = useState(saved.notes);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const closed = saved.status === "closed";
  const dirty = title !== saved.title || notes !== saved.notes;
  const s = saved.snapshot;

  const act = async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  // Unsaved edits travel with a status change, so closing a case never drops them.
  const change = (status?: CaseStatus) =>
    act(async () => onChanged(await updateCase(saved.id, { ...(title.trim() ? { title } : {}), notes, ...(status ? { status } : {}) })));

  return (
    <Card testId="case-detail" eyebrow={`Case ${saved.id}: ${STATUS_LABEL[saved.status]}`} title={saved.company}>
      <p className="mb-3 mt-1 text-sm text-slate-400">
        Saved {when(saved.created_at)}. Last changed {when(saved.updated_at)}.
        {!s.matched_example && " The inputs were entered or edited by the user and are not verified against any filing."}
      </p>
      <div className="glass-tile mb-4 p-4 text-sm text-slate-200">
        <p>
          Result when saved: <strong>{s.risk_level} risk</strong>, fusion percentile {fmtPct(s.fusion_percentile)} (financial {fmtPct(s.financial_percentile)}, text{" "}
          {fmtPct(s.nlp_percentile)}).{s.fiscal_year ? ` FY${s.fiscal_year}.` : ""}
        </p>
        <p className="mt-1 text-xs text-slate-400">A statistical rank, not a finding or accusation of fraud.</p>
        {saved.model_changed && <p className="mt-1 text-xs text-amber-200">The model has changed since this was saved, so a new analysis may differ.</p>}
      </div>

      <label className="block text-xs text-slate-400" htmlFor="case-title">
        Title
      </label>
      <input id="case-title" className={FIELD} value={title} maxLength={120} disabled={closed || busy} onChange={(e) => setTitle(e.target.value)} />
      <label className="mt-3 block text-xs text-slate-400" htmlFor="case-notes">
        Notes
      </label>
      <textarea id="case-notes" className={`${FIELD} h-40 resize-y`} value={notes} maxLength={20000} disabled={closed || busy} onChange={(e) => setNotes(e.target.value)} />
      {closed && <p className="mt-2 text-xs text-slate-400">This case is closed. Reopen it to edit.</p>}

      <div className="mt-4 flex flex-wrap gap-2">
        {closed ? (
          <button type="button" className={PRIMARY} disabled={busy} onClick={() => void act(async () => onChanged(await updateCase(saved.id, { status: "open" })))}>
            Reopen case
          </button>
        ) : (
          <>
            <button type="button" className={PRIMARY} disabled={busy || !dirty} onClick={() => void change()}>
              Save changes
            </button>
            <button type="button" className={QUIET} disabled={busy} onClick={() => void change(saved.status === "open" ? "in_review" : "open")}>
              {saved.status === "open" ? "Mark in review" : "Mark open"}
            </button>
            <button type="button" className={QUIET} disabled={busy} onClick={() => void change("closed")}>
              Close case
            </button>
          </>
        )}
        <button type="button" className={QUIET} disabled={busy} onClick={() => onOpen(saved)}>
          Open in Analyze
        </button>
        <button
          type="button"
          className={`${BUTTON} text-red-300 ring-red-400/30 hover:bg-red-500/10`}
          disabled={busy}
          onClick={() => (confirming ? void act(async () => (await deleteCase(saved.id), onDeleted())) : setConfirming(true))}
        >
          {confirming ? "Confirm delete (cannot be undone)" : "Delete"}
        </button>
      </div>
      {error && (
        <p role="alert" className="mt-3 text-sm text-red-300">
          {error}
        </p>
      )}
    </Card>
  );
}

export default function CasesPage({ onOpen }: { onOpen: (c: SavedCase) => void }) {
  const [rows, setRows] = useState<CaseSummary[] | null>(null);
  const [selected, setSelected] = useState<SavedCase | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(
    () =>
      fetchCases()
        .then((d) => setRows(d.cases))
        .catch((e) => setError(messageOf(e))),
    [],
  );
  useEffect(() => void reload(), [reload]);

  const open = (id: number) => {
    setError(null);
    fetchCase(id)
      .then(setSelected)
      .catch((e) => setError(messageOf(e)));
  };

  return (
    <div className="space-y-6">
      {error && (
        <div role="alert" className="rounded-2xl border border-red-400/40 bg-red-500/10 p-4 text-sm text-red-200">
          {error}
        </div>
      )}
      {rows?.length === 0 && (
        <Card title="No saved cases yet" subtitle="Analyze a company, then press Save case under the result.">
          <p className="text-sm text-slate-400">Cases are kept in a file on this computer.</p>
        </Card>
      )}
      {rows && rows.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2" aria-label="Saved cases">
          {rows.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                aria-pressed={selected?.id === c.id}
                onClick={() => open(c.id)}
                className={`glass-tile w-full p-4 text-left transition hover:bg-white/[0.07] ${selected?.id === c.id ? "ring-1 ring-indigo-400/60" : ""}`}
              >
                <span className="flex justify-between gap-3">
                  <span className="break-words text-sm font-semibold text-white">{c.title}</span>
                  <span className="shrink-0 text-xs text-slate-300">{STATUS_LABEL[c.status]}</span>
                </span>
                <span className="mt-1 block text-xs text-slate-400">
                  {c.company} &middot; {c.risk_level} risk, percentile {fmtPct(c.fusion_percentile)}. Changed {when(c.updated_at)}.
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {selected && (
        <Detail
          // a new version of the case resets the editable fields
          key={`${selected.id}-${selected.updated_at}-${selected.status}`}
          saved={selected}
          onOpen={onOpen}
          onChanged={(c) => (setSelected(c), void reload())}
          onDeleted={() => (setSelected(null), void reload())}
        />
      )}
    </div>
  );
}
