import type { Items, PredictRequest } from "./types";

export interface FieldDef {
  key: string;
  label: string;
}

/** Inputs in Compustat units (US$ millions; share price in US$), grouped for the form. */
export const FIELD_GROUPS: { title: string; hint?: string; open: boolean; fields: FieldDef[] }[] = [
  {
    title: "Company size and assets",
    open: true,
    fields: [
      { key: "at", label: "Total assets" },
      { key: "act", label: "Current assets" },
      { key: "ppegt", label: "Gross PP&E" },
      { key: "invt", label: "Inventories" },
      { key: "ivst", label: "Short-term investments" },
      { key: "ivao", label: "Other investments and advances" },
    ],
  },
  {
    title: "Revenue and costs",
    open: true,
    fields: [
      { key: "sale", label: "Net sales / revenue" },
      { key: "cogs", label: "Cost of goods sold" },
    ],
  },
  {
    title: "Receivables and payables",
    open: true,
    fields: [
      { key: "rect", label: "Receivables" },
      { key: "ap", label: "Accounts payable" },
    ],
  },
  {
    title: "Liabilities and equity",
    open: true,
    fields: [
      { key: "lt", label: "Total liabilities" },
      { key: "lct", label: "Current liabilities" },
      { key: "dlc", label: "Short-term debt" },
      { key: "dltt", label: "Long-term debt" },
      { key: "ceq", label: "Common equity" },
      { key: "re", label: "Retained earnings" },
      { key: "pstk", label: "Preferred stock" },
    ],
  },
  {
    title: "Profitability",
    open: false,
    fields: [
      { key: "ni", label: "Net income" },
      { key: "ib", label: "Income before extraordinary items" },
      { key: "dp", label: "Depreciation" },
      { key: "xint", label: "Interest expense" },
      { key: "txt", label: "Income taxes" },
      { key: "txp", label: "Income taxes payable" },
    ],
  },
  {
    title: "Cash, financing and market data",
    hint: "The model does not use operating cash flow; cash and financing items are shown here.",
    open: false,
    fields: [
      { key: "che", label: "Cash and equivalents" },
      { key: "dltis", label: "Long-term debt issuance" },
      { key: "sstk", label: "Stock sale" },
      { key: "csho", label: "Shares outstanding (millions)" },
      { key: "prcc_f", label: "Fiscal-year-end share price (US$)" },
    ],
  },
];

/** Optional pre-computed ratios (Bao et al.); blank ones are imputed with training medians. */
export const RATIO_FIELDS: FieldDef[] = [
  { key: "dch_rec", label: "Change in receivables / avg assets" },
  { key: "dch_inv", label: "Change in inventory / avg assets" },
  { key: "soft_assets", label: "Soft assets / assets" },
  { key: "ch_rsst", label: "Change in RSST accruals" },
  { key: "ch_cs", label: "Change in cash sales" },
  { key: "ch_cm", label: "Change in cash margin" },
  { key: "ch_roa", label: "Change in ROA" },
  { key: "ch_fcf", label: "Change in free cash flow" },
  { key: "dch_wc", label: "Change in working capital" },
  { key: "issue", label: "Security issuance (0 or 1)" },
  { key: "bm", label: "Book-to-market" },
  { key: "dpi", label: "Depreciation index" },
  { key: "reoa", label: "Retained earnings / assets" },
  { key: "EBIT", label: "EBIT / assets" },
];

export const ALL_KEYS = FIELD_GROUPS.flatMap((g) => g.fields.map((f) => f.key));
export const MIN_MDA_CHARS = 200;

export type Draft = Record<string, string>;

function toNumber(raw: string): number {
  const text = raw.trim().replace(/,/g, "");
  return text === "" ? NaN : Number(text);
}

/** Blank cells are omitted (the model imputes them); only finite numbers are sent. */
export function parseItems(draft: Draft): Items {
  const out: Items = {};
  for (const [key, raw] of Object.entries(draft)) {
    const value = toNumber(raw);
    if (Number.isFinite(value) && raw.trim() !== "") out[key] = value;
  }
  return out;
}

export function buildRequest(current: Draft, previous: Draft, mdaText: string, ratios: Draft = {}): PredictRequest {
  const prev = parseItems(previous);
  const rat = parseItems(ratios);
  return {
    financial_features: parseItems(current),
    ...(Object.keys(prev).length ? { previous_year_features: prev } : {}),
    ...(Object.keys(rat).length ? { supplied_ratios: rat } : {}),
    mda_text: mdaText,
  };
}

export function toDraft(items: Items | undefined): Draft {
  return Object.fromEntries(Object.entries(items ?? {}).map(([k, v]) => [k, String(v)]));
}

export interface Problems {
  fields: Record<string, string>; // "current.at" / "previous.sale" -> message
  mda?: string;
}

export function validate(current: Draft, previous: Draft, mdaText: string, ratios: Draft = {}): Problems {
  const fields: Record<string, string> = {};
  for (const [scope, draft] of [["current", current], ["previous", previous], ["ratio", ratios]] as const) {
    for (const [key, raw] of Object.entries(draft)) {
      if (raw.trim() !== "" && !Number.isFinite(toNumber(raw))) fields[`${scope}.${key}`] = "Enter a number";
    }
  }
  const at = toNumber(current.at ?? "");
  if (!Number.isFinite(at) || at <= 0) fields["current.at"] = "Total assets (US$ millions) is required and must be positive";
  const prevAt = previous.at?.trim() ? toNumber(previous.at) : NaN;
  if (previous.at?.trim() && Number.isFinite(prevAt) && prevAt <= 0) fields["previous.at"] = "Must be positive";
  const text = mdaText.trim();
  let mda: string | undefined;
  if (text.length === 0) mda = "Please provide MD&A text.";
  else if (text.length < MIN_MDA_CHARS) mda = `Please provide at least ${MIN_MDA_CHARS} characters of MD&A text.`;
  return { fields, mda };
}

export const hasProblems = (p: Problems) => Object.keys(p.fields).length > 0 || p.mda !== undefined;
