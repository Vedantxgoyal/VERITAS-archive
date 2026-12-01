import { useState, type FormEvent } from "react";
import { fetchCompanies, fetchCompany, messageOf, saveCase } from "@/api/client";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import { useRequest } from "@/hooks/useRequest";
import type { SavedCase } from "@/lib/types";

const FIELD = "mt-1 w-full rounded-xl border border-white/10 bg-black/40 p-3 text-sm text-slate-100";

/** Starts a case for one company and its filing. A filing you typed yourself is saved from Analyze filing. */
export default function NewCaseForm({ onCreated, onCancel }: { onCreated: (c: SavedCase) => void; onCancel: () => void }) {
  const companies = useRequest("companies", fetchCompanies);
  const toast = useToast();
  const [companyId, setCompanyId] = useState("");
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    if (!companyId || busy) return;
    setBusy(true);
    setError(null);
    try {
      const { request } = await fetchCompany(companyId);
      const made = await saveCase(request, title.trim(), notes);
      toast(`Case ${made.id} created`);
      onCreated(made);
    } catch (err) {
      setError(messageOf(err));
      setBusy(false);
    }
  };

  return (
    <Card testId="new-case" eyebrow="New investigation" title="Start a case">
      {companies.error ? (
        <ErrorState message={companies.error} onRetry={companies.retry} />
      ) : !companies.data ? (
        <LoadingState message="Loading companies..." />
      ) : (
        <form onSubmit={(e) => void create(e)} className="mt-3 space-y-3">
          <label className="block text-xs text-slate-400">
            Company and filing
            <select className={FIELD} required value={companyId} onChange={(e) => setCompanyId(e.target.value)}>
              <option value="">Choose a company</option>
              {companies.data.companies
                .filter((c) => c.risk_level !== null)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name.replace(" (synthetic)", "")} {c.real ? `(FY${c.fiscal_year} MD&A)` : "(fictional)"}
                  </option>
                ))}
            </select>
          </label>
          <label className="block text-xs text-slate-400">
            Title (the company name if left empty)
            <input className={FIELD} maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className="block text-xs text-slate-400">
            First notes
            <textarea className={`${FIELD} h-24 resize-y`} maxLength={20000} value={notes} onChange={(e) => setNotes(e.target.value)} />
          </label>
          <div className="flex gap-2">
            <button type="submit" className={buttonClass("primary", "sm")} disabled={!companyId || busy}>
              {busy ? "Creating..." : "Create case"}
            </button>
            <button type="button" className={buttonClass("quiet", "sm")} onClick={onCancel}>
              Cancel
            </button>
          </div>
          {error && <ErrorState message={error} />}
        </form>
      )}
    </Card>
  );
}
