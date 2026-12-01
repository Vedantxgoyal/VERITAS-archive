import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { CompanyInvestigation, PassageIndex } from "./lib/types";

// Each passage starts with characters that take two UTF-16 units, so any unit/code point mix-up moves every mark.
const PARTS = ["\u{1F4C8}\u{1F4C8} Overview: the credit facility was renewed.", "\u{1D54D} Receivables grew while the credit facility shrank.", "Étude: nothing notable here — segments only."];
const TEXT = PARTS.join("\n");
const chars = Array.from(TEXT);
/** Code point positions of the nth occurrence, as the server would report them. */
const place = (word: string, n = 0): [number, number] => {
  let unit = -1;
  for (let i = 0; i <= n; i++) unit = TEXT.indexOf(word, unit + 1);
  const start = Array.from(TEXT.slice(0, unit)).length;
  return [start, start + Array.from(word).length];
};
const bounds = PARTS.map((p) => place(p));

const passage = (i: number, contribution: number, marked: string | null) => {
  const [start, end] = bounds[i];
  const highlights: [number, number][] = [];
  if (marked) {
    const [a, b] = place(marked, TEXT.indexOf(marked) >= TEXT.indexOf(PARTS[i]) ? 0 : 1);
    highlights.push([a - start, b - start]);
  }
  return { index: i + 1, start, end, contribution, contribution_with_generic_terms: contribution, highlights, terms: marked ? [{ term: marked.toLowerCase(), contribution, count: 1 }] : [] };
};

const INDEX: PassageIndex = {
  text: TEXT,
  source: { company: "Alpha Inc.", description: "Real historical filing from the research dataset.", fiscal_year: 2014, filing: { cik: 7, filename: "7_2014.htm", section: "Item 7 (MD&A)" }, text_characters: chars.length, text_sha256: "feedbeef" },
  passages: [passage(0, -0.01, "renewed"), passage(1, 0.05, "Receivables"), passage(2, 0, null)],
  terms: [
    { term: "credit facility", contribution: 0.04, generic: false, spans: [place("credit facility", 0), place("credit facility", 1)] },
    { term: "the", contribution: 0.02, generic: true, spans: [place("the", 0)] },
  ],
  generic_rule: "Generic rule.", method: "Approximation: not evidence of wrongdoing.", units: "logit",
};

const DETAIL: CompanyInvestigation = {
  company: { id: "alpha", name: "Alpha Inc.", real: true, fiscal_year: 2014, description: "", tags: [], cik: 7, total_assets: 1, risk_level: "High", fusion_percentile: 99, financial_percentile: 98, nlp_percentile: 90, unscored_reason: null },
  request: { financial_features: { at: 1 }, mda_text: TEXT },
  result: {
    financial_score: -4, nlp_score: -1, fusion_score: -3, financial_percentile: 98, nlp_percentile: 90, fusion_percentile: 99, score_type: "logit", risk_level: "High",
    model_agreement: { label: "agree", percentile_gap: 8, note: "" }, top_financial_factors: [], top_text_signals: [], text_contribution_to_fusion: 0.1,
    trace: { financial_features_total: 49, financial_features_imputed: 0, financial_features_clipped: 0, text_characters: chars.length, vocabulary_size: 1, vocabulary_terms_matched: 1, previous_year_supplied: true, ratios_supplied: 0 },
    timing_ms: 1, warnings: [], limitations: [], model_version: "v",
  },
  investigation: {
    source: INDEX.source,
    reasons: { groups: [], intercept: -5, fusion_score: -3, note: "" },
    factors: [{ feature: "rect_at", label: "Receivables / total assets", group: "g", category: "Liquidity", contribution: 0.3, value: 0.2, standardised_value: 1, training_median: 0.1, training_low: 0, training_high: 0.5, estimated: false, clipped: false }],
    passages: { passages_total: 3, raising: [], lowering: [], term_total: 0, generic_total: 0, generic_rule: "", method: "" },
    peers: { available: false, reason: "x", fiscal_year: null, peers: 0, definition: "", features: [] },
  },
};

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

function mockApi(overrides: Record<string, () => Promise<Response>> = {}) {
  const routes: Record<string, () => Promise<Response>> = {
    "/health": () => json({ status: "ok", model_loaded: true }),
    "/demos": () => json({ disclaimer: "d", companies: [] }),
    "/companies": () => json({ companies: [DETAIL.company] }),
    "/companies/alpha/investigation": () => json(DETAIL),
    "/passages": () => json(INDEX),
    ...overrides,
  };
  const fn = vi.fn((url: string, init?: RequestInit) => {
    void init;
    return (routes[url.replace("/api", "")] ?? (() => json({ detail: "unknown company" }, 404)))();
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

const open = async (path = "/companies/alpha/evidence") => {
  window.history.pushState({}, "", path);
  const view = render(<App />);
  await screen.findAllByTestId("indexed-passage");
  return view;
};
const shown = () => screen.getAllByTestId("indexed-passage").map((p) => Number(p.getAttribute("data-index")));
const marks = (kind: string) => [...document.querySelectorAll(`mark[data-kinds~="${kind}"]`)].map((m) => m.textContent);
const texts = () => screen.getAllByTestId("passage-text").map((p) => p.textContent);

describe("evidence explorer", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("ranks the attributed passages, quoting them exactly and marking the stored positions", async () => {
    const fn = mockApi();
    await open();
    expect(shown()).toEqual([2, 1]);
    expect(texts()).toEqual([PARTS[1], PARTS[0]]);
    expect(marks("weight")).toEqual(["Receivables", "renewed"]);
    const sent = fn.mock.calls.find((c) => c[0] === "/api/passages")!;
    expect(JSON.parse(sent[1]!.body as string)).toEqual(DETAIL.request);
    fireEvent.click(screen.getByLabelText("Highlight influential words"));
    expect(marks("weight")).toEqual([]);
    expect(screen.getByRole("link", { name: /sec\.gov/ })).toHaveAttribute("href", expect.stringContaining("CIK=7"));
    expect(screen.getByText("Filing date").parentElement).toHaveTextContent("Not available");
  });

  it("jumps to a chosen term's places in the full text and steps through them", async () => {
    mockApi();
    await open();
    fireEvent.click(screen.getByRole("button", { name: /^credit facility/ }));
    expect(shown()).toEqual([1, 2, 3]);
    expect(texts()).toEqual(PARTS);
    expect(marks("term")).toEqual(["credit facility", "credit facility"]);
    expect(marks("current")).toEqual(["credit facility"]);
    const walker = screen.getByTestId("walker");
    expect(walker).toHaveTextContent('"credit facility": 1 of 2');
    const current = () => document.querySelector('mark[data-kinds~="current"]')!.closest("article")!.getAttribute("data-index");
    expect(current()).toBe("1");
    fireEvent.click(within(walker).getByRole("button", { name: "Next" }));
    expect(walker).toHaveTextContent("2 of 2");
    expect(current()).toBe("2");
    fireEvent.click(within(walker).getByRole("button", { name: "Next" }));
    expect(current()).toBe("1");
  });

  it("hides generic words until asked", async () => {
    mockApi();
    await open();
    const list = screen.getByRole("region", { name: "Text contributors" });
    expect(within(list).queryByRole("button", { name: /^the / })).not.toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Include generic and size words"));
    expect(within(list).getByRole("button", { name: /^the / })).toBeInTheDocument();
  });

  it("searches non-ASCII text and says a search is not model evidence", async () => {
    mockApi();
    await open();
    const box = screen.getByLabelText("Search the filing text");
    fireEvent.change(box, { target: { value: "étude" } });
    expect(marks("current")).toEqual(["Étude"]);
    expect(screen.getByTestId("walker")).toHaveTextContent("1 of 1 (text search, not model evidence)");
    fireEvent.change(box, { target: { value: "zzz" } });
    expect(screen.getByTestId("walker")).toHaveTextContent("no place found");
    expect(marks("search")).toEqual([]);
  });

  it("explains a financial contributor without claiming a passage, and offers a search", async () => {
    mockApi();
    await open();
    fireEvent.click(screen.getByRole("button", { name: /^Receivables \/ total assets/ }));
    const detail = screen.getByRole("region", { name: "Selected financial contributor" });
    expect(detail).toHaveTextContent("no passage is its evidence");
    expect(marks("current")).toEqual([]);
    fireEvent.click(within(detail).getByRole("button", { name: 'Search the text for "receivable"' }));
    expect(marks("current")).toEqual(["Receivable"]);
  });

  it("filters by direction and shows the neighbouring passages on request", async () => {
    mockApi();
    await open();
    fireEvent.change(screen.getByLabelText("Filter by direction"), { target: { value: "lowering" } });
    expect(shown()).toEqual([1]);
    const article = screen.getByTestId("indexed-passage");
    expect(article).not.toHaveTextContent("Receivables grew");
    fireEvent.click(within(article).getByRole("button", { name: "Show context" }));
    expect(article).toHaveTextContent("Receivables grew");
    expect(texts()).toEqual([PARTS[0]]);
  });

  it("copies an exact citation and quote for the chosen passage", async () => {
    mockApi();
    const writeText = vi.fn(() => Promise.resolve());
    vi.stubGlobal("navigator", { ...window.navigator, clipboard: { writeText } });
    await open();
    fireEvent.click(within(screen.getAllByTestId("indexed-passage")[0]).getByRole("button", { name: "Details" }));
    fireEvent.click(screen.getByRole("button", { name: "Copy quote with citation" }));
    const [start, end] = bounds[1];
    expect(writeText).toHaveBeenCalledWith(`"${PARTS[1]}"\n\nAlpha Inc., FY2014, MD&A (Item 7) text, file 7_2014.htm (CIK 7), characters ${start}-${end} of the analysed text, text SHA-256 feedbeef.`);
    expect(await screen.findByText("Quote and citation copied")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add to investigation (not implemented)" })).toBeDisabled();
  });

  it("keeps bookmarks for the same text, storing positions only", async () => {
    mockApi();
    const view = await open();
    fireEvent.click(within(screen.getAllByTestId("indexed-passage")[0]).getByRole("button", { name: "Bookmark" }));
    expect(window.localStorage.getItem("veritas.bookmarks")).toBe(JSON.stringify({ feedbeef: [bounds[1][0]] }));
    view.unmount();
    await open();
    fireEvent.click(screen.getByLabelText("Bookmarked only (1)"));
    expect(shown()).toEqual([2]);
    fireEvent.click(screen.getByRole("button", { name: "Bookmarked" }));
    expect(screen.getByText(/No bookmarked passage matches/)).toBeInTheDocument();
  });

  it("ignores a damaged bookmark store", async () => {
    window.localStorage.setItem("veritas.bookmarks", "not json");
    mockApi();
    await open();
    expect(screen.getByLabelText("Bookmarked only (0)")).toBeInTheDocument();
  });

  it("lists companies to explore and marks the explorer in the menu", async () => {
    mockApi();
    window.history.pushState({}, "", "/evidence");
    render(<App />);
    const link = await screen.findByRole("link", { name: /Alpha Inc\./ });
    expect(link).toHaveAttribute("href", "/companies/alpha/evidence");
    fireEvent.click(link);
    await screen.findAllByTestId("indexed-passage");
    expect(document.title).toBe("Evidence explorer · VERITAS");
  });

  it("asks for an analysis before exploring the current one", async () => {
    mockApi();
    window.history.pushState({}, "", "/evidence/current");
    render(<App />);
    expect(await screen.findByText("No analysis yet")).toBeInTheDocument();
  });

  it("reports a failure and retries", async () => {
    let calls = 0;
    mockApi({ "/passages": () => (++calls === 1 ? json({}, 500) : json(INDEX)) });
    window.history.pushState({}, "", "/companies/alpha/evidence");
    render(<App />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findAllByTestId("indexed-passage")).toHaveLength(2);
  });
});
