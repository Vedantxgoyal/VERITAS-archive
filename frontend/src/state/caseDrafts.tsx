import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export interface CaseDraft {
  title: string;
  notes: string;
}

interface Drafts {
  drafts: Record<number, CaseDraft>;
  /** Pass null to drop the draft (saved, discarded or deleted). */
  setDraft: (id: number, draft: CaseDraft | null) => void;
}

const DraftContext = createContext<Drafts>({ drafts: {}, setDraft: () => {} });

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

  const unsaved = Object.keys(drafts).length > 0;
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

  const value = useMemo(() => ({ drafts, setDraft }), [drafts, setDraft]);
  return <DraftContext.Provider value={value}>{children}</DraftContext.Provider>;
}

export const useCaseDrafts = () => useContext(DraftContext);
