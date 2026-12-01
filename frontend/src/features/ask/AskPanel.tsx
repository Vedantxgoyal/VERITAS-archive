import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { askFiling, fetchAskEvaluation, messageOf } from "@/api/client";
import { buttonClass } from "@/components/ui/button";
import Card from "@/components/ui/Card";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useToast } from "@/components/ui/Toast";
import AddToCase from "@/features/evidence/AddToCase";
import { useRequest } from "@/hooks/useRequest";
import { citation } from "@/lib/citation";
import { segments, type Mark } from "@/lib/highlight";
import type { AskResult, FoundPassage, PredictRequest } from "@/lib/types";

const EXAMPLES = [
  "What explains the change in operating cash flow?",
  "How much were capital expenditures?",
  "Why did gross margin change?",
  "What legal proceedings are described?",
];

/** The exact passage, with its closest sentence and the matched words marked. Positions count characters. */
function Quote({ passage: p }: { passage: FoundPassage }) {
  const chars = Array.from(p.text);
  const marks: Mark[] = [{ start: p.sentence[0], end: p.sentence[1], kind: "search" }, ...p.highlights.map(([start, end]) => ({ start, end, kind: "weight" as const }))];
  return (
    <p data-testid="quote" className="whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-300">
      {segments(chars, 0, chars.length, marks).map((s) => {
        const word = s.kinds.includes("weight");
        const sentence = s.kinds.includes("search");
        if (!word && !sentence) return s.text;
        return (
          <mark key={s.start} data-kinds={s.kinds.join(" ")} className={word ? "rounded-sm bg-glow/30 font-semibold text-white" : "bg-white/10 text-white"}>
            {s.text}
          </mark>
        );
      })}
    </p>
  );
}

function Passage({ rank, passage: p, result, request, explorer }: { rank: number; passage: FoundPassage; result: AskResult; request: PredictRequest; explorer: string }) {
  const toast = useToast();
  const [adding, setAdding] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(citation(result.source, p.start, p.end, p.text));
      toast("Quote and citation copied");
    } catch {
      toast("The browser did not allow copying.");
    }
  };
  return (
    <article data-testid="found-passage" aria-label={`Evidence ${rank}`} className="glass space-y-3 p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold text-white">Evidence {rank}</h2>
        <p className="font-mono text-xs text-slate-400">
          Passage {p.index} of {result.passages_total}, characters {p.start.toLocaleString("en-US")}-{p.end.toLocaleString("en-US")}
        </p>
      </div>
      <Quote passage={p} />
      <p className="text-xs text-slate-400">Matched words: {p.matched.join(", ")}.</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={buttonClass("quiet", "sm")} onClick={() => void copy()}>
          Copy quote with citation
        </button>
        <Link to={`${explorer}?passage=${p.index}`} className={buttonClass("quiet", "sm")}>
          Show in the filing
        </Link>
        <button type="button" className={buttonClass("quiet", "sm")} aria-expanded={adding} onClick={() => setAdding(!adding)}>
          Add to a case
        </button>
      </div>
      {adding && <AddToCase request={request} textSha={result.source.text_sha256} start={p.start} end={p.end} />}
    </article>
  );
}

function Tested() {
  const { data, error } = useRequest("ask-evaluation", fetchAskEvaluation);
  if (error) return <p className="text-xs text-amber-200">{error}</p>;
  if (!data) return null;
  const { answerable: a, unanswerable: u, judgement: j } = data.summary;
  return (
    <div data-testid="evaluation" className="text-xs leading-relaxed text-slate-400">
      <p>
        On {a.questions} answerable test questions, all the expected evidence was among the results for <strong className="text-white">{a.complete}</strong>; part of it for {a.partial};
        none for {a.missed}; and {a.wrongly_declined} was wrongly declined. The first result was relevant for {a.first_passage_relevant}. It declined {u.correctly_declined} of{" "}
        {u.questions} unanswerable questions and {j.correctly_declined} of {j.questions} asking for a judgement.
      </p>
      <p className="mt-1">Run {data.run_at.slice(0, 10)} on two real filings.</p>
      {!data.verified_by && <p className="mt-1 text-amber-200">A person has not yet verified the expected answers, so treat these figures as provisional.</p>}
      {!data.current && <p className="mt-1 text-amber-200">The search has changed since this run, so these figures may no longer apply.</p>}
    </div>
  );
}

interface Props {
  request: PredictRequest;
  /** where "Show in the filing" leads */
  explorer: string;
}

export default function AskPanel({ request, explorer }: Props) {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [asked, setAsked] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (text: string) => {
    const q = text.trim();
    if (q.length < 3 || busy) return;
    setQuestion(q);
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await askFiling(request, q));
      setAsked((list) => [q, ...list.filter((x) => x !== q)].slice(0, 6));
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void run(question);
  };

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_18rem]">
      <div className="space-y-4">
        <form onSubmit={submit} className="glass p-5">
          <label htmlFor="question" className="text-lg font-semibold text-white">
            Ask a question about this filing
          </label>
          <div className="mt-3 flex flex-wrap gap-3">
            <input id="question" value={question} maxLength={300} onChange={(e) => setQuestion(e.target.value)} placeholder="Name the item or topic you want to find" className="min-w-0 flex-1 rounded-full border border-white/10 bg-black/40 px-5 py-3 text-sm text-ink placeholder:text-slate-400" />
            <button type="submit" className={buttonClass()} disabled={busy || question.trim().length < 3}>
              {busy ? "Searching..." : "Find evidence"}
            </button>
          </div>
          <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Example questions">
            {EXAMPLES.map((q) => (
              <button key={q} type="button" disabled={busy} onClick={() => void run(q)} className="rounded-full px-3 py-1.5 text-xs text-slate-200 ring-1 ring-white/15 hover:bg-white/10">
                {q}
              </button>
            ))}
          </div>
        </form>

        {error && <ErrorState message={error} onRetry={() => void run(question)} />}
        {busy && <LoadingState message="Searching the filing..." />}
        <div aria-live="polite" className="space-y-4">
          {result && !result.answerable && (
            <Card testId="declined" eyebrow="No answer" title="No evidence to show" subtitle={result.reason ?? undefined}>
              {result.terms.length > 0 && (
                <ul className="flex flex-wrap gap-2" aria-label="Words looked for">
                  {result.terms.map((t) => (
                    <li key={t.word} className={`rounded-full px-3 py-1 text-xs ring-1 ${t.found_in ? "text-slate-200 ring-white/15" : "text-amber-200 ring-amber-400/40"}`}>
                      {t.word}: {t.found_in ? `in ${t.found_in} passage${t.found_in === 1 ? "" : "s"}` : "not in this text"}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          )}
          {result?.answerable && (
            <>
              <p className="text-sm text-slate-200" data-testid="answer-lead">
                {result.passages.length} passage{result.passages.length === 1 ? "" : "s"} may answer "{result.question}". Read them: VERITAS writes no answer of its own.
              </p>
              {result.passages.map((p, i) => (
                <Passage key={`${result.question}-${p.index}`} rank={i + 1} passage={p} result={result} request={request} explorer={explorer} />
              ))}
            </>
          )}
        </div>
      </div>

      <aside className="space-y-4">
        <div className="glass space-y-3 p-4">
          <h2 className="label-eyebrow">How this works</h2>
          <p className="text-xs leading-relaxed text-slate-300">
            {result?.method ??
              "Word matching over this filing only: passages are ranked by how many of the question's less common words they contain. Nothing is written, calculated or interpreted, and fraud questions are declined."}
          </p>
          <Tested />
        </div>
        {asked.length > 0 && (
          <div className="glass p-4">
            <h2 className="label-eyebrow mb-2">Asked this visit</h2>
            <ul className="space-y-1">
              {asked.map((q) => (
                <li key={q}>
                  <button type="button" disabled={busy} onClick={() => void run(q)} className="py-1 text-left text-xs text-slate-200 hover:text-glow">
                    {q}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </aside>
    </div>
  );
}
