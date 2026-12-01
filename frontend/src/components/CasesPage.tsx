import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { deleteCase, fetchCase, fetchCases, messageOf, updateCase } from "@/api/client";
import { fmtPct, when } from "@/lib/format";
import type { CaseStatus, CaseSummary, SavedCase } from "@/lib/types";
import CaseEvidenceList from "@/features/cases/CaseEvidenceList";
import CaseTimeline from "@/features/cases/CaseTimeline";
import NewCaseForm from "@/features/cases/NewCaseForm";
import { downloadCaseReport } from "@/lib/download";
import { useCaseDrafts, type CaseDraft } from "@/state/caseDrafts";
import { buttonClass } from "./ui/button";
import Card from "./ui/Card";
import { ErrorState, LoadingState } from "./ui/States";
import { useToast } from "./ui/Toast";

export const STATUS_LABEL: Record<CaseStatus, string> = { open: "Open", in_review: "In review", closed: "Closed" };
const FIELD = "mt-1 w-full rounded-xl border border-white/10 bg-black/30 p-3 text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-brand-500/40 disabled:opacity-60";

interface DetailProps {
  saved: SavedCase;
  onChanged: (c: SavedCase) => void;
  /** The case changed on the server through one of its passages. */
  onRefresh: () => void;
  onDeleted: () => void;
  onOpen: (c: SavedCase) => void;
}

function Detail({ saved, onChanged, onRefresh, onDeleted, onOpen }: DetailProps) {
  const { drafts, setDraft, evidenceNotes } = useCaseDrafts();
  const toast = useToast();
  const [reports, setReports] = useState(0);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const closed = saved.status === "closed";
  const stored: CaseDraft = { title: saved.title, notes: saved.notes };
  const { title, notes } = (!closed && drafts[saved.id]) || stored;
  const dirty = title !== saved.title || notes !== saved.notes;
  const unsavedPassageNote = !closed && Object.values(evidenceNotes).some((d) => d.caseId === saved.id);
  const version = `${saved.updated_at}-${saved.status}`;
  const s = saved.snapshot;

  const edit = (change: Partial<CaseDraft>) => {
    const next = { title, notes, ...change };
    setDraft(saved.id, next.title === saved.title && next.notes === saved.notes ? null : next);
  };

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
  const apply = (body: Parameters<typeof updateCase>[1], message: string) =>
    act(async () => {
      const updated = await updateCase(saved.id, body);
      setDraft(saved.id, null);
      toast(message);
      onChanged(updated);
    });
  // Unsaved edits travel with a status change, so closing a case never drops them.
  const change = (status?: CaseStatus) =>
    apply({ ...(title.trim() ? { title } : {}), notes, ...(status ? { status } : {}) }, status ? `Case ${saved.id}: ${STATUS_LABEL[status]}` : "Changes saved");

  return (
    <>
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
      <input id="case-title" className={FIELD} value={title} maxLength={120} disabled={closed || busy} onChange={(e) => edit({ title: e.target.value })} />
      <label className="mt-3 block text-xs text-slate-400" htmlFor="case-notes">
        Notes
      </label>
      <textarea id="case-notes" className={`${FIELD} h-40 resize-y`} value={notes} maxLength={20000} disabled={closed || busy} onChange={(e) => edit({ notes: e.target.value })} />
      {closed && <p className="mt-2 text-xs text-slate-400">This case is closed. Reopen it to edit.</p>}
      {dirty && <p className="mt-2 text-xs text-amber-200">Unsaved changes. They are kept while you move around, but not if you reload the page.</p>}

      <div className="mt-4 flex flex-wrap gap-2">
        {closed ? (
          <button type="button" className={buttonClass("primary", "sm")} disabled={busy} onClick={() => void apply({ status: "open" }, `Case ${saved.id} reopened`)}>
            Reopen case
          </button>
        ) : (
          <>
            <button type="button" className={buttonClass("primary", "sm")} disabled={busy || !dirty} onClick={() => void change()}>
              Save changes
            </button>
            {dirty && (
              <button type="button" className={buttonClass("quiet", "sm")} disabled={busy} onClick={() => setDraft(saved.id, null)}>
                Discard changes
              </button>
            )}
            <button type="button" className={buttonClass("quiet", "sm")} disabled={busy} onClick={() => void change(saved.status === "open" ? "in_review" : "open")}>
              {saved.status === "open" ? "Mark in review" : "Mark open"}
            </button>
            <button type="button" className={buttonClass("quiet", "sm")} disabled={busy} onClick={() => void change("closed")}>
              Close case
            </button>
          </>
        )}
        <button type="button" className={buttonClass("quiet", "sm")} disabled={busy} onClick={() => onOpen(saved)}>
          Open in Analyze
        </button>
        <button
          type="button"
          className={buttonClass("quiet", "sm")}
          disabled={busy || dirty || unsavedPassageNote}
          onClick={() =>
            void act(async () => {
              await downloadCaseReport(saved.id, saved.company);
              toast("Report downloaded");
              setReports((n) => n + 1);
            })
          }
        >
          Export report
        </button>
        <button
          type="button"
          className={buttonClass("danger", "sm")}
          disabled={busy}
          onClick={() =>
            confirming
              ? void act(async () => {
                  await deleteCase(saved.id);
                  setDraft(saved.id, null);
                  toast(`Case ${saved.id} deleted`);
                  onDeleted();
                })
              : setConfirming(true)
          }
        >
          {confirming ? "Confirm delete (cannot be undone)" : "Delete"}
        </button>
        {confirming && (
          <button type="button" className={buttonClass("quiet", "sm")} disabled={busy} onClick={() => setConfirming(false)}>
            Keep case
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="mt-3 text-sm text-red-300">
          {error}
        </p>
      )}
      <p className="mt-3 text-xs text-slate-400">
        {dirty || unsavedPassageNote ? "Save or discard your changes before exporting, so the report matches the case." : "The report is a web page: open it and print to save a PDF."}
      </p>
    </Card>
    <CaseEvidenceList key={version} caseId={saved.id} closed={closed} onChanged={onRefresh} />
    <CaseTimeline caseId={saved.id} version={`${version}-${reports}`} />
    </>
  );
}

interface Props {
  selectedId: number | null;
  onSelect: (id: number | null) => void;
  onOpen: (c: SavedCase) => void;
}

export default function CasesPage({ selectedId, onSelect, onOpen }: Props) {
  const { drafts } = useCaseDrafts();
  const [params, setParams] = useSearchParams();
  const status = params.get("status") ?? "all";
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);
  const [rows, setRows] = useState<CaseSummary[] | null>(null);
  const [loaded, setLoaded] = useState<SavedCase | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [caseError, setCaseError] = useState<string | null>(null);

  const reload = useCallback(() => {
    setListError(null);
    return fetchCases()
      .then((d) => setRows(d.cases))
      .catch((e) => setListError(messageOf(e)));
  }, []);
  useEffect(() => void reload(), [reload]);

  const known = selectedId !== null && Number.isInteger(selectedId);
  useEffect(() => {
    setCaseError(null);
    if (selectedId === null) return;
    if (!known) {
      setCaseError("There is no such case.");
      return;
    }
    let current = true; // a slow reply for a case that is no longer selected is ignored
    fetchCase(selectedId)
      .then((c) => current && setLoaded(c))
      .catch((e) => current && setCaseError(messageOf(e)));
    return () => {
      current = false;
    };
  }, [selectedId, known]);

  const selected = loaded && loaded.id === selectedId ? loaded : null;
  const refresh = () => {
    if (selectedId !== null)
      fetchCase(selectedId)
        .then(setLoaded)
        .catch((e) => setCaseError(messageOf(e)));
    void reload();
  };
  const text = query.trim().toLowerCase();
  const shown = (rows ?? []).filter((c) => (status === "all" || c.status === status) && `${c.title} ${c.company}`.toLowerCase().includes(text));

  return (
    <div className="space-y-6">
      {listError && <ErrorState message={listError} onRetry={() => void reload()} />}
      {!rows && !listError && <LoadingState message="Loading cases..." />}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className={buttonClass("primary", "sm")} aria-expanded={creating} onClick={() => setCreating(!creating)}>
          New investigation
        </button>
        {rows && rows.length > 0 && (
          <>
            <input type="search" aria-label="Search cases" placeholder="Search by title or company" value={query} onChange={(e) => setQuery(e.target.value)} className="rounded-full border border-white/10 bg-black/40 px-4 py-2 text-sm text-ink placeholder:text-slate-400" />
            <select
              aria-label="Filter by status"
              value={status}
              onChange={(e) => setParams(e.target.value === "all" ? {} : { status: e.target.value }, { replace: true })}
              className="rounded-full border border-white/10 bg-black/40 px-4 py-2 text-sm text-ink"
            >
              <option value="all">All statuses</option>
              {Object.entries(STATUS_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <span role="status" className="ml-auto text-xs text-slate-400">
              {shown.length} of {rows.length} cases
            </span>
          </>
        )}
      </div>
      {creating && (
        <NewCaseForm
          onCancel={() => setCreating(false)}
          onCreated={(c) => {
            setCreating(false);
            void reload();
            onSelect(c.id);
          }}
        />
      )}
      {rows && rows.length > 0 && shown.length === 0 && <p className="text-sm text-slate-300">No case matches.</p>}
      {rows?.length === 0 && (
        <Card title="No saved cases yet" subtitle="Press New investigation, or press Save case under a result.">
          <p className="text-sm text-slate-400">Cases are kept in a file on this computer.</p>
        </Card>
      )}
      {shown.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2" aria-label="Saved cases">
          {shown.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                aria-pressed={selectedId === c.id}
                onClick={() => onSelect(c.id)}
                className={`glass-tile w-full p-4 text-left transition hover:bg-white/[0.07] ${selectedId === c.id ? "ring-1 ring-glow/60" : ""}`}
              >
                <span className="flex justify-between gap-3">
                  <span className="break-words text-sm font-semibold text-white">{c.title}</span>
                  <span className="shrink-0 text-xs text-slate-300">{STATUS_LABEL[c.status]}</span>
                </span>
                <span className="mt-1 block text-xs text-slate-400">
                  {c.company} &middot; {c.risk_level} risk, percentile {fmtPct(c.fusion_percentile)}. Changed {when(c.updated_at)}.
                </span>
                {drafts[c.id] && c.status !== "closed" && <span className="mt-1 block text-xs text-amber-200">Unsaved changes</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
      {caseError && <ErrorState message={caseError} />}
      {known && !selected && !caseError && <LoadingState message="Loading the case..." />}
      {selected && !caseError && (
        <Detail
          // a new version of the case resets the delete confirmation and any error
          key={`${selected.id}-${selected.updated_at}-${selected.status}`}
          saved={selected}
          onOpen={onOpen}
          onRefresh={refresh}
          onChanged={(c) => {
            setLoaded(c);
            void reload();
          }}
          onDeleted={() => {
            setLoaded(null);
            onSelect(null);
            void reload();
          }}
        />
      )}
    </div>
  );
}
