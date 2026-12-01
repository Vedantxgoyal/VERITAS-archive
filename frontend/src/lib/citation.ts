import type { Investigation } from "./types";

type Source = Investigation["source"];

/** A reference that can be checked later: who, which file, which characters, and a fingerprint of the text. */
export function citation(source: Source, start: number, end: number, quote?: string): string {
  const parts = [
    source.company,
    source.fiscal_year === null ? "fiscal year unknown" : `FY${source.fiscal_year}`,
    "MD&A (Item 7) text",
    source.filing ? `file ${source.filing.filename} (CIK ${source.filing.cik})` : "no source file",
    `characters ${start}-${end} of the analysed text`,
    `text SHA-256 ${source.text_sha256}`,
  ];
  const reference = parts.join(", ") + ".";
  return quote === undefined ? reference : `"${quote}"\n\n${reference}`;
}

/** How the analysed text was obtained, as far as the source record shows. */
export function extractionMethod(source: Source): string {
  if (source.filing) return "Item 7 text taken from the EDGAR-CORPUS research dataset";
  if (source.description.startsWith("Fictional")) return "Synthetic text written for this demonstration";
  return "Entered or edited by the user; not checked against any filing";
}
