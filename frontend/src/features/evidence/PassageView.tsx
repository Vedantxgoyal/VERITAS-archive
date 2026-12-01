import { segments, type Mark, type MarkKind } from "@/lib/highlight";
import { signed, tone } from "@/lib/format";
import type { IndexedPassage } from "@/lib/types";

// a later entry wins where kinds overlap
const STYLE: [MarkKind, string][] = [
  ["weight", "bg-glow/20 text-white"],
  ["search", "bg-white/25 text-white underline decoration-white/70 underline-offset-2"],
  ["term", "bg-brand-500/60 text-white"],
  ["current", "bg-amber-300 text-black"],
];

export function Marked({ chars, from, to, marks }: { chars: string[]; from: number; to: number; marks: Mark[] }) {
  return (
    <>
      {segments(chars, from, to, marks).map((s) => {
        if (s.kinds.length === 0) return s.text;
        const [, style] = [...STYLE].reverse().find(([kind]) => s.kinds.includes(kind))!;
        return (
          <mark key={s.start} data-kinds={s.kinds.join(" ")} className={`rounded-sm ${style}`}>
            {s.text}
          </mark>
        );
      })}
    </>
  );
}

interface Props {
  chars: string[];
  passage: IndexedPassage;
  total: number;
  marks: Mark[];
  selected: boolean;
  bookmarked: boolean;
  /** neighbouring passages to show around this one, when context is open */
  context?: { before?: IndexedPassage; after?: IndexedPassage; open: boolean; toggle: () => void };
  onDetails: () => void;
  onBookmark: () => void;
}

const SMALL = "rounded-full px-2.5 py-1 text-xs ring-1 ring-white/15 hover:bg-white/10";

export default function PassageView({ chars, passage: p, total, marks, selected, bookmarked, context, onDetails, onBookmark }: Props) {
  const neighbour = (n: IndexedPassage | undefined) =>
    context?.open && n ? <p className="whitespace-pre-wrap break-words py-2 text-sm leading-relaxed text-slate-400">{chars.slice(n.start, n.end).join("")}</p> : null;
  return (
    <article data-testid="indexed-passage" data-index={p.index} aria-label={`Passage ${p.index}`} className={`rounded-xl border p-4 ${selected ? "border-glow/60 bg-brand-500/10" : "border-white/[0.08] bg-black/20"}`}>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <p className="font-mono text-xs text-slate-400">
          Passage {p.index} of {total}
          {p.contribution !== 0 && <span className={`ml-3 ${tone(p.contribution)}`}>{signed(p.contribution, 4)}</span>}
        </p>
        <span className="flex gap-2">
          {context && (
            <button type="button" className={SMALL} aria-expanded={context.open} onClick={context.toggle}>
              {context.open ? "Hide context" : "Show context"}
            </button>
          )}
          <button type="button" className={`${SMALL} ${bookmarked ? "bg-amber-400/15 text-amber-200" : ""}`} aria-pressed={bookmarked} onClick={onBookmark}>
            {bookmarked ? "Bookmarked" : "Bookmark"}
          </button>
          <button type="button" className={SMALL} aria-pressed={selected} onClick={onDetails}>
            Details
          </button>
        </span>
      </div>
      {neighbour(context?.before)}
      <p data-testid="passage-text" className="whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-100">
        <Marked chars={chars} from={p.start} to={p.end} marks={marks} />
      </p>
      {neighbour(context?.after)}
    </article>
  );
}
