import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export interface CaseDraft {
  title: string;
  notes: string;
}

interface Drafts {
  drafts: Record<number, CaseDraft>;
  /** Pass null to drop the draft (saved, discarded or deleted). */
  setDraft: (id: number, draft: CaseDraft | null) => void;
  /** Unsaved notes on quoted passages, by passage id. */
  evidenceNotes: Record<number, { caseId: number; note: string }>;
  setEvidenceNote: (evidenceId: number, draft: { caseId: number; note: string } | null) => void;
}

const DraftContext = createContext<Drafts>({ drafts: {}, setDraft: () => {}, evidenceNotes: {}, setEvidenceNote: () => {} });

/** Unsaved title and note edits, kept while moving between cases and pages. */
export function CaseDraftsProvider({ children }: { children: ReactNode }) {
  const [drafts, setDrafts] = useState<Record<number, CaseDraft>>({});
  const setDraft = useCallback((id: number, draft: CaseDraft | null) => {
    setDrafts((all) => {
      const next = { ...all };
      if (draft) next[id] = draft;
      else delete next[id];
      return next;
    });
  }, []);

  const [evidenceNotes, setNotes] = useState<Drafts["evidenceNotes"]>({});
  const setEvidenceNote = useCallback<Drafts["setEvidenceNote"]>((evidenceId, draft) => {
    setNotes((all) => {
      const next = { ...all };
      if (draft) next[evidenceId] = draft;
      else delete next[evidenceId];
      return next;
    });
  }, []);

  const unsaved = Object.keys(drafts).length > 0 || Object.keys(evidenceNotes).length > 0;
  useEffect(() => {
    if (!unsaved) return;
    // closing or reloading the tab would lose them, so the browser asks first
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);

  const value = useMemo(() => ({ drafts, setDraft, evidenceNotes, setEvidenceNote }), [drafts, setDraft, evidenceNotes, setEvidenceNote]);
  return <DraftContext.Provider value={value}>{children}</DraftContext.Provider>;
}

export const useCaseDrafts = () => useContext(DraftContext);
