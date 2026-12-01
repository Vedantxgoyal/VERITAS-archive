/** Percentiles: whole numbers, but one decimal from 99 up so 99.6 is never shown as 100. */
export const fmtPct = (p: number) => (p >= 99 ? Math.min(p, 99.9).toFixed(1) : p.toFixed(0));

/** A signed score contribution. */
export const signed = (v: number, d = 3) => (v >= 0 ? "+" : "-") + Math.abs(v).toFixed(d);
/** Four significant figures, or a dash when there is no value. */
export const short = (v: number | null) => (v === null ? "-" : String(Number(v.toPrecision(4))));
/** Colour of a contribution: direction only, never a risk level. */
export const tone = (v: number) => (v > 0 ? "text-raise" : "text-lower");
/** US$ millions with separators. */
export const money = (v: number | null) => (v === null ? "-" : Math.round(v).toLocaleString("en-US"));
/** An ISO time as "YYYY-MM-DD HH:MM UTC". */
export const when = (iso: string) => iso.slice(0, 16).replace("T", " ") + " UTC";
