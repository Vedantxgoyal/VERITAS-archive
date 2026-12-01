import { useEffect, useMemo, useRef, useState } from "react";
import { buttonClass } from "@/components/ui/button";
import Tabs from "@/components/ui/Tabs";
import { useBookmarks } from "@/hooks/useBookmarks";
import { findAll, type Mark, type Span } from "@/lib/highlight";
import type { IndexedPassage, InvestigateResponse, PassageIndex, PredictRequest } from "@/lib/types";
import DetailsPanel from "./DetailsPanel";
import PassageView from "./PassageView";
import SignalsPanel, { type Selection } from "./SignalsPanel";

type Pane = "signals" | "text" | "details";
type View = "ranked" | "full";
type Direction = "all" | "raising" | "lowering";
/** Which set of places the previous and next buttons walk through. */
type Walk = "term" | "search";

const FIELD = "rounded-full border border-white/10 bg-black/40 px-3 py-2 text-sm text-ink placeholder:text-slate-400";
const PANEL = "glass p-4 xl:sticky xl:top-4 xl:max-h-[calc(100svh-2rem)] xl:overflow-y-auto";

/** The passage holding a position: the last one starting at or before it. */
const holding = (passages: IndexedPassage[], at: number) => passages.find((p) => at >= p.start && at < p.end);

interface Props {
  data: InvestigateResponse;
  index: PassageIndex;
  request: PredictRequest;
  /** a passage number to open at, from a link elsewhere */
  startAt?: number | null;
}

export default function EvidenceExplorer({ data, index, request, startAt = null }: Props) {
  const opening = index.passages.some((p) => p.index === startAt) ? startAt : null;
  const chars = useMemo(() => Array.from(index.text), [index.text]);
  const [pane, setPane] = useState<Pane>("text");
  const [view, setView] = useState<View>(opening ? "full" : "ranked");
  const [direction, setDirection] = useState<Direction>("all");
  const [onlyBookmarks, setOnlyBookmarks] = useState(false);
  const [weights, setWeights] = useState(true);
  const [selection, setSelection] = useState<Selection>(null);
  const [passageIndex, setPassageIndex] = useState<number | null>(opening);
  const [query, setQuery] = useState("");
  const [walk, setWalk] = useState<Walk>("term");
  const [cursor, setCursor] = useState(0);
  const [context, setContext] = useState<number[]>([]);
  const [jump, setJump] = useState(0);
  const bookmarks = useBookmarks(index.source.text_sha256);
  const textRef = useRef<HTMLDivElement>(null);

  const shown = useMemo(() => {
    const kept = index.passages.filter(
      (p) =>
        (direction === "all" || (direction === "raising" ? p.contribution > 0 : p.contribution < 0)) &&
        (!onlyBookmarks || bookmarks.marked.has(p.start)),
    );
    if (view === "full" || onlyBookmarks) return kept;
    // ranked: only passages the text model attributes something to, largest first
    return kept.filter((p) => p.contribution !== 0).sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution));
  }, [index.passages, direction, onlyBookmarks, bookmarks.marked, view]);

  const searchHits = useMemo(() => findAll(index.text, query), [index.text, query]);
  const term = selection?.type === "term" ? index.terms.find((t) => t.term === selection.term) : undefined;
  const hits: Span[] = walk === "search" ? searchHits : (term?.spans ?? []);
  const at = hits.length ? Math.min(cursor, hits.length - 1) : 0;
  const current = hits[at];

  // after a new choice or a step, bring the current place into view
  useEffect(() => {
    if (jump) textRef.current?.querySelector('[data-kinds~="current"]')?.scrollIntoView?.({ block: "center", behavior: "smooth" });
  }, [jump]);

  useEffect(() => {
    if (opening) textRef.current?.querySelector(`[data-index="${opening}"]`)?.scrollIntoView?.({ block: "center" });
  }, [opening]);

  /** Shows the whole text with the chosen set of places, starting at the given one. */
  const goTo = (kind: Walk, position: number) => {
    setWalk(kind);
    setCursor(position);
    setView("full");
    setDirection("all");
    setOnlyBookmarks(false);
    setPane("text");
    setJump((n) => n + 1);
  };

  const select = (next: Selection) => {
    setSelection(next);
    if (next?.type === "term") goTo("term", 0);
    if (next?.type === "factor") {
      setWalk("search");
      setPane("details");
    }
  };

  const search = (value: string) => {
    setQuery(value);
    if (value.trim()) goTo("search", 0);
  };

  const step = (by: number) => {
    const next = (at + by + hits.length) % hits.length;
    setCursor(next);
    setPane("text");
    // a filter may be hiding the passage that holds the next place
    if (!shown.some((p) => holding([p], hits[next][0]))) {
      setView("full");
      setDirection("all");
      setOnlyBookmarks(false);
    }
    setJump((n) => n + 1);
  };

  const marksFor = (p: IndexedPassage): Mark[] => [
    ...(weights ? p.highlights.map(([a, b]) => ({ start: p.start + a, end: p.start + b, kind: "weight" as const })) : []),
    ...(term?.spans.map(([start, end]) => ({ start, end, kind: "term" as const })) ?? []),
    ...searchHits.map(([start, end]) => ({ start, end, kind: "search" as const })),
    ...(current ? [{ start: current[0], end: current[1], kind: "current" as const }] : []),
  ];

  const chosen = index.passages.find((p) => p.index === passageIndex) ?? null;
  const pick = (p: IndexedPassage) => {
    setPassageIndex(p.index);
    setPane("details");
  };
  const hide = (p: Pane) => (pane === p ? "" : "hidden xl:block");
  const walkLabel = walk === "search" ? `"${query.trim()}"` : term ? `"${term.term}"` : "";

  return (
    <div className="space-y-4">
      <div className="xl:hidden">
        <Tabs label="Explorer panels" panelId="explorer" tabs={[["signals", "Signals"], ["text", "Filing text"], ["details", "Details"]]} value={pane} onChange={setPane} />
      </div>
      <div id="explorer" className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 xl:grid-cols-[14rem_minmax(0,1fr)_17rem] 2xl:grid-cols-[17rem_minmax(0,1fr)_20rem]">
        <aside aria-label="Signals" className={`${PANEL} ${hide("signals")}`}>
          <SignalsPanel data={data} index={index} selection={selection} onSelect={select} />
        </aside>

        <section aria-label="Filing text" className={`space-y-3 ${hide("text")}`}>
          <div className="glass z-20 space-y-3 p-3 lg:sticky lg:top-2">
            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-full border border-white/10 p-0.5" role="group" aria-label="Text view">
                {(["ranked", "full"] as View[]).map((v) => (
                  <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)} className={`rounded-full px-3 py-1.5 text-xs font-semibold ${view === v ? "bg-brand-500/30 text-white" : "text-slate-400 hover:text-white"}`}>
                    {v === "ranked" ? "Evidence passages" : "Full text"}
                  </button>
                ))}
              </div>
              <select aria-label="Filter by direction" value={direction} onChange={(e) => setDirection(e.target.value as Direction)} className={FIELD}>
                <option value="all">All directions</option>
                <option value="raising">Raising the text score</option>
                <option value="lowering">Lowering the text score</option>
              </select>
              <input type="search" aria-label="Search the filing text" placeholder="Search the filing text" value={query} onChange={(e) => search(e.target.value)} className={`${FIELD} min-w-40 flex-1`} />
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-slate-300">
              <label className="flex items-center gap-2 py-1">
                <input type="checkbox" checked={weights} onChange={(e) => setWeights(e.target.checked)} />
                Highlight influential words
              </label>
              <label className="flex items-center gap-2 py-1">
                <input type="checkbox" checked={onlyBookmarks} onChange={(e) => setOnlyBookmarks(e.target.checked)} />
                Bookmarked only ({bookmarks.marked.size})
              </label>
              <span role="status" className="ml-auto">
                {shown.length} of {index.passages.length} passages
              </span>
            </div>
            {walkLabel && (walk === "term" ? term : query.trim()) && (
              <div className="flex flex-wrap items-center gap-3 text-xs text-slate-200" data-testid="walker">
                <span aria-live="polite">
                  {hits.length ? `${walkLabel}: ${at + 1} of ${hits.length}` : `${walkLabel}: no place found`}
                  {walk === "search" && " (text search, not model evidence)"}
                </span>
                <button type="button" className={buttonClass("quiet", "sm")} disabled={!hits.length} onClick={() => step(-1)}>
                  Previous
                </button>
                <button type="button" className={buttonClass("quiet", "sm")} disabled={!hits.length} onClick={() => step(1)}>
                  Next
                </button>
              </div>
            )}
            {bookmarks.failed && <p className="text-xs text-amber-200">This browser would not save the bookmark; it lasts only until you leave the page.</p>}
          </div>

          <div ref={textRef} className="space-y-3">
            {shown.length === 0 && (
              <p className="glass p-5 text-sm text-slate-300">{onlyBookmarks ? "No bookmarked passage matches. Press Bookmark on a passage to keep it." : "No passage matches these filters."}</p>
            )}
            {shown.map((p) => (
              <PassageView
                key={p.index}
                chars={chars}
                passage={p}
                total={index.passages.length}
                marks={marksFor(p)}
                selected={passageIndex === p.index}
                bookmarked={bookmarks.marked.has(p.start)}
                context={
                  view === "ranked" || onlyBookmarks
                    ? {
                        before: index.passages[p.index - 2],
                        after: index.passages[p.index],
                        open: context.includes(p.index),
                        toggle: () => setContext((open) => (open.includes(p.index) ? open.filter((i) => i !== p.index) : [...open, p.index])),
                      }
                    : undefined
                }
                onDetails={() => pick(p)}
                onBookmark={() => bookmarks.toggle(p.start)}
              />
            ))}
          </div>
        </section>

        <aside aria-label="Details" className={`${PANEL} ${hide("details")}`}>
          <DetailsPanel
            data={data}
            index={index}
            request={request}
            selection={selection}
            passage={chosen}
            bookmarked={chosen !== null && bookmarks.marked.has(chosen.start)}
            onBookmark={() => chosen && bookmarks.toggle(chosen.start)}
            onSearch={search}
          />
        </aside>
      </div>
    </div>
  );
}
