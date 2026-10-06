/** Percentiles: whole numbers, but one decimal from 99 up so 99.6 is never shown as 100. */
export const fmtPct = (p: number) => (p >= 99 ? Math.min(p, 99.9).toFixed(1) : p.toFixed(0));
