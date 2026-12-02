import { useState } from "react";
import { Link } from "react-router-dom";
import { addEvidence, fetchCasesFor, messageOf, saveCase } from "@/api/client";
import { buttonClass } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { useRequest } from "@/hooks/useRequest";
import type { PredictRequest } from "@/lib/types";
import { PUBLIC_DEMO } from "@/lib/publicDemo";

interface Props {
  request: PredictRequest;
  textSha: string;
  start: number;
  end: number;
}

const NEW = "new";

/** Puts this passage in a case saved with exactly this text, or starts such a case. */
export default function AddToCase(props: Props) {
  return PUBLIC_DEMO ? null : <CaseChooser {...props} />;
}

function CaseChooser({ request, textSha, start, end }: Props) {
  const [version, setVersion] = useState(0);
  const cases = useRequest(`cases-for:${textSha}:${version}`, () => fetchCasesFor(textSha));
  const toast = useToast();
  const [choice, setChoice] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [addedTo, setAddedTo] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const open = cases.data?.cases.filter((c) => c.status !== "closed") ?? [];
  const closed = (cases.data?.cases.length ?? 0) - open.length;
  const target = choice || (open[0] ? String(open[0].id) : NEW);

  const add = async () => {
    setBusy(true);
    setError(null);
    try {
      let id = Number(target);
      if (target === NEW) {
        id = (await saveCase(request)).id;
        setChoice(String(id)); // if adding then fails, a second try uses this case instead of making another
        setVersion((n) => n + 1);
      }
      await addEvidence(id, { start, end, text_sha256: textSha, note: note || undefined });
      setAddedTo(id);
      setNote("");
      toast(`Passage added to case ${id}`);
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-2 rounded-xl border border-white/10 p-3" role="group" aria-label="Add to investigation">
      <p className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-300">Add to investigation</p>
      {cases.error ? (
        <ErrorState message={cases.error} onRetry={cases.retry} />
      ) : !cases.data ? (
        <p className="text-xs text-slate-400">Looking for cases on this text...</p>
      ) : (
        <>
          <select aria-label="Case" value={target} onChange={(e) => setChoice(e.target.value)} className="w-full rounded-lg border border-white/10 bg-black/40 p-2 text-sm text-ink">
            {open.map((c) => (
              <option key={c.id} value={c.id}>
                Case {c.id}: {c.title}
              </option>
            ))}
            <option value={NEW}>A new case with this filing</option>
          </select>
          <textarea aria-label="Why this passage matters" placeholder="Why this passage matters (optional)" maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} className="h-16 w-full resize-y rounded-lg border border-white/10 bg-black/40 p-2 text-sm text-ink placeholder:text-slate-400" />
          <button type="button" className={buttonClass("primary", "sm")} disabled={busy} onClick={() => void add()}>
            {busy ? "Adding..." : "Add passage"}
          </button>
          {closed > 0 && (
            <p className="text-xs text-slate-400">
              {closed} closed case{closed === 1 ? "" : "s"} on this text; reopen to add to {closed === 1 ? "it" : "them"}.
            </p>
          )}
        </>
      )}
      {addedTo !== null && (
        <Link to={`/cases/${addedTo}`} className="block text-xs text-glow underline underline-offset-2">
          Open case {addedTo}
        </Link>
      )}
      {error && <ErrorState message={error} />}
    </div>
  );
}
