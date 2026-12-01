/**
 * Positions from the API count characters (code points). JavaScript strings count UTF-16 units, which
 * differ for characters such as emoji, so all slicing here goes through an array of code points.
 */

export type Span = [number, number];
export type MarkKind = "weight" | "term" | "search" | "current";

export interface Mark {
  start: number;
  end: number;
  kind: MarkKind;
}

export interface Segment {
  start: number;
  text: string;
  kinds: MarkKind[];
}

/** Cuts chars[from..to) wherever a mark begins or ends, and says which kinds cover each piece. */
export function segments(chars: string[], from: number, to: number, marks: Mark[]): Segment[] {
  const inside = marks.filter((m) => m.end > from && m.start < to);
  const cuts = new Set([from, to]);
  for (const m of inside) {
    cuts.add(Math.max(from, m.start));
    cuts.add(Math.min(to, m.end));
  }
  const points = [...cuts].sort((a, b) => a - b);
  return points.slice(0, -1).map((start, i) => {
    const end = points[i + 1];
    const kinds = inside.filter((m) => m.start <= start && m.end >= end).map((m) => m.kind);
    return { start, text: chars.slice(start, end).join(""), kinds: [...new Set(kinds)] };
  });
}

/** Every occurrence of `query` in `text`, ignoring case, as code point positions. */
export function findAll(text: string, query: string, limit = 2000): Span[] {
  if (query.trim() === "") return [];
  const pattern = new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "giu");
  const out: Span[] = [];
  let units = 0; // position reached, in UTF-16 units
  let points = 0; // the same position, in code points
  const advance = (target: number) => {
    points += Array.from(text.slice(units, target)).length;
    units = target;
    return points;
  };
  for (const match of text.matchAll(pattern)) {
    const start = advance(match.index);
    out.push([start, advance(match.index + match[0].length)]);
    if (out.length >= limit) break;
  }
  return out;
}
