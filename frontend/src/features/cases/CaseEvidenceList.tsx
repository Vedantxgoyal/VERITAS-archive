import { useState } from "react";
import { fetchCaseEvidence, messageOf, removeEvidence, updateEvidence } from "@/api/client";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { useRequest } from "@/hooks/useRequest";
import { when } from "@/lib/format";
import type { CaseEvidence } from "@/lib/types";
import { useCaseDrafts } from "@/state/caseDrafts";
import ScrollArea from "@/components/ui/ScrollArea";

function Item({ item, closed, onChanged }: { item: CaseEvidence; closed: boolean; onChanged: () => void }) {
  const { evidenceNotes, setEvidenceNote } = useCaseDrafts();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const note = (!closed && evidenceNotes[item.id]?.note) ?? false;
  const value = typeof note === "string" ? note : item.note;
  const dirty = value !== item.note;
  const where = `characters ${item.start}-${item.end}`;

  const act = async (work: () => Promise<unknown>, message: string) => {
    setBusy(true);
    setError(null);
    try {
      await work();
      setEvidenceNote(item.id, null);
      toast(message);
      onChanged();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <li data-testid="case-evidence" className="glass-tile space-y-2 p-4">
      <p className="font-mono text-xs text-slate-400">
        Characters {item.start.toLocaleString("en-US")}-{item.end.toLocaleString("en-US")}, added {when(item.created_at)}
      </p>
      <ScrollArea label="Quoted passage" className="max-h-48 overflow-y-auto">
        <blockquote className="whitespace-pre-wrap break-words border-l-2 border-glow/50 pl-3 text-sm leading-relaxed text-slate-100">{item.quote}</blockquote>
      </ScrollArea>
      <label className="block text-xs text-slate-400">
        Your note on this passage
        <textarea
          aria-label={`Note on ${where}`}
          className="mt-1 h-20 w-full resize-y rounded-xl border border-white/10 bg-black/30 p-3 text-sm text-slate-100 disabled:opacity-60"
          value={value}
          maxLength={2000}
          disabled={closed || busy}
          onChange={(e) => setEvidenceNote(item.id, e.target.value === item.note ? null : { caseId: item.case_id, note: e.target.value })}
        />
      </label>
      {!closed && (
        <div className="flex flex-wrap gap-2">
          {dirty && (
            <>
              <button type="button" className={buttonClass("primary", "sm")} disabled={busy} onClick={() => void act(() => updateEvidence(item.case_id, item.id, value), "Passage note saved")}>
                Save note
              </button>
              <button type="button" className={buttonClass("quiet", "sm")} disabled={busy} onClick={() => setEvidenceNote(item.id, null)}>
                Discard note changes
              </button>
            </>
          )}
          <button
            type="button"
            className={buttonClass("danger", "sm")}
            disabled={busy}
            onClick={() => (confirming ? void act(() => removeEvidence(item.case_id, item.id), "Passage removed") : setConfirming(true))}
          >
            {confirming ? "Confirm removal" : "Remove passage"}
          </button>
          {confirming && (
            <button type="button" className={buttonClass("quiet", "sm")} disabled={busy} onClick={() => setConfirming(false)}>
              Keep passage
            </button>
          )}
        </div>
      )}
      {error && <ErrorState message={error} />}
    </li>
  );
}

export default function CaseEvidenceList({ caseId, closed, onChanged }: { caseId: number; closed: boolean; onChanged: () => void }) {
  const [version, setVersion] = useState(0);
  const { data, error, retry } = useRequest(`case-evidence:${caseId}:${version}`, () => fetchCaseEvidence(caseId));
  const changed = () => {
    setVersion((n) => n + 1);
    onChanged();
  };
  return (
    <Card testId="case-evidence-list" eyebrow="Evidence" title="Quoted passages" subtitle="Passages you selected, quoted exactly from the text this case was saved with. Selecting a passage is not a finding.">
      {error ? (
        <ErrorState message={error} onRetry={retry} />
      ) : !data ? (
        <LoadingState message="Loading passages..." />
      ) : data.evidence.length === 0 ? (
        <p className="text-sm text-slate-300">
          No passage yet. Open the Evidence explorer for this company or analysis, press Details on a passage, then Add to investigation.
        </p>
      ) : (
        <ul className="space-y-3">
          {data.evidence.map((item) => (
            <Item key={item.id} item={item} closed={closed} onChanged={changed} />
          ))}
        </ul>
      )}
    </Card>
  );
}
