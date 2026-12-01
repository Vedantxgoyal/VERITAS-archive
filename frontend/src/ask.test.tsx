import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { AskEvaluation, AskResult, CompanyInvestigation, PassageIndex } from "./lib/types";

// a character that takes two UTF-16 units sits before the marked word, so unit and code point positions differ
const PASSAGE = "\u{1F4C8} Receivables rose. Cash flow fell as shipments slipped.";
const REQUEST = { financial_features: { at: 1 }, mda_text: PASSAGE };
const points = (word: string): [number, number] => {
  const start = Array.from(PASSAGE.slice(0, PASSAGE.indexOf(word))).length;
  return [start, start + Array.from(word).length];
};
const SOURCE = { company: "Alpha Inc.", description: "Real historical filing from the research dataset.", fiscal_year: 2014, filing: { cik: 1, filename: "a.htm", section: "Item 7" }, text_characters: PASSAGE.length, text_sha256: "feed" };

const FOUND: AskResult = {
  question: "Why did cash flow fall?", answerable: true, reason: null, terms: [{ word: "cash", found_in: 1 }], passages_total: 4, method: "Word matching.", source: SOURCE,
  passages: [{ index: 3, start: 100, end: 150, text: PASSAGE, score: 2, coverage: 1, matched: ["cash", "flow"], highlights: [points("Cash"), points("flow")], sentence: points("Cash flow fell as shipments slipped.") }],
};
const DECLINED: AskResult = { ...FOUND, question: "lobbying spend", answerable: false, passages: [], reason: "Not enough evidence: no passage holds enough of the question's words.", terms: [{ word: "lobbying", found_in: 0 }, { word: "spend", found_in: 2 }] };
const EVALUATION: AskEvaluation = {
  run_at: "2026-12-01T10:00:00", verified_by: null, current: true,
  summary: { answerable: { questions: 20, complete: 14, partial: 2, missed: 3, wrongly_declined: 1, first_passage_relevant: 12 }, unanswerable: { questions: 7, correctly_declined: 7 }, judgement: { questions: 1, correctly_declined: 1 } },
};

const passage = (index: number) => ({ index, start: index * 10, end: index * 10 + 5, contribution: 0, contribution_with_generic_terms: 0, highlights: [], terms: [] });
const INDEX: PassageIndex = { text: "x".repeat(80), source: SOURCE, passages: [passage(1), passage(2), passage(3)], terms: [], generic_rule: "", method: "", units: "" };
const DETAIL = {
  company: { id: "alpha", name: "Alpha Inc.", real: true, fiscal_year: 2014, description: "", tags: [], cik: 1, total_assets: 1, risk_level: "Low", fusion_percentile: 1, financial_percentile: 1, nlp_percentile: 1, unscored_reason: null },
  request: REQUEST,
  result: { financial_score: 0, nlp_score: 0, fusion_score: 0, financial_percentile: 1, nlp_percentile: 1, fusion_percentile: 1, score_type: "", risk_level: "Low", model_agreement: { label: "agree", percentile_gap: 0, note: "" }, top_financial_factors: [], top_text_signals: [], text_contribution_to_fusion: 0, trace: {}, timing_ms: 1, warnings: [], limitations: [], model_version: "v" },
  investigation: { source: SOURCE, reasons: { groups: [], intercept: 0, fusion_score: 0, note: "" }, factors: [], passages: { passages_total: 3, raising: [], lowering: [], term_total: 0, generic_total: 0, generic_rule: "", method: "" }, peers: { available: false, reason: "x", fiscal_year: null, peers: 0, definition: "", features: [] } },
} as unknown as CompanyInvestigation;

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
function mockApi(overrides: Record<string, () => Promise<Response>> = {}) {
  const fn = vi.fn((url: string, init?: RequestInit) => {
    const path = url.replace("/api", "").split("?")[0];
    if (overrides[path]) return overrides[path]();
    if (path === "/health") return json({ status: "ok", model_loaded: true });
    if (path === "/demos") return json({ disclaimer: "d", companies: [] });
    if (path === "/companies") return json({ companies: [DETAIL.company] });
    if (path === "/companies/alpha/investigation") return json(DETAIL);
    if (path === "/ask/evaluation") return json(EVALUATION);
    if (path === "/passages") return json(INDEX);
    if (path === "/cases") return json({ cases: [] });
    if (path === "/ask") return json(JSON.parse(init!.body as string).question.includes("lobbying") ? DECLINED : FOUND);
    return json({ detail: "unknown company" }, 404);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}
const openAt = (path: string) => {
  window.history.pushState({}, "", path);
  return render(<App />);
};
const ask = async (text: string) => {
  fireEvent.change(await screen.findByLabelText("Ask a question about this filing"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Find evidence" }));
};
const marked = (kind: string) => [...screen.getByTestId("quote").querySelectorAll(`mark[data-kinds~="${kind}"]`)].map((m) => m.textContent).join("|");

describe("ask the filing", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("sends the filing with the question and shows exact quotes with the stored positions marked", async () => {
    const fn = mockApi();
    openAt("/companies/alpha/ask");
    await ask("  Why did cash flow fall?  ");
    const found = await screen.findByTestId("found-passage");
    const sent = fn.mock.calls.find((c) => c[0] === "/api/ask")!;
    expect(JSON.parse(sent[1]!.body as string)).toEqual({ request: REQUEST, question: "Why did cash flow fall?" });
    expect(screen.getByTestId("quote").textContent).toBe(PASSAGE);
    expect(marked("weight")).toBe("Cash|flow");
    expect(marked("search")).toBe("Cash| |flow| fell as shipments slipped.");
    expect(found).toHaveTextContent("Passage 3 of 4, characters 100-150");
    expect(screen.getByTestId("answer-lead")).toHaveTextContent("VERITAS writes no answer of its own");
    expect(within(found).getByRole("link", { name: "Show in the filing" })).toHaveAttribute("href", "/companies/alpha/evidence?passage=3");
  });

  it("declines with the reason and shows which words are missing, without any passage", async () => {
    mockApi();
    openAt("/companies/alpha/ask");
    await ask("lobbying spend");
    const declined = await screen.findByTestId("declined");
    expect(declined).toHaveTextContent("Not enough evidence");
    expect(declined).toHaveTextContent("lobbying: not in this text");
    expect(declined).toHaveTextContent("spend: in 2 passages");
    expect(screen.queryByTestId("found-passage")).not.toBeInTheDocument();
  });

  it("states how the search performed and that no person has verified it", async () => {
    mockApi();
    openAt("/companies/alpha/ask");
    const figures = await screen.findByTestId("evaluation");
    expect(figures).toHaveTextContent("20 answerable test questions");
    expect(figures).toHaveTextContent("for 14; part of it for 2; none for 3; and 1 was wrongly declined");
    expect(figures).toHaveTextContent("declined 7 of 7 unanswerable");
    expect(figures).toHaveTextContent("not yet verified");
    expect(figures).not.toHaveTextContent("search has changed");
  });

  it("warns when the saved figures no longer describe the search", async () => {
    mockApi({ "/ask/evaluation": () => json({ ...EVALUATION, current: false, verified_by: "A person" }) });
    openAt("/companies/alpha/ask");
    const figures = await screen.findByTestId("evaluation");
    expect(figures).toHaveTextContent("search has changed");
    expect(figures).not.toHaveTextContent("not yet verified");
  });

  it("runs an example question and lets it be asked again", async () => {
    const fn = mockApi();
    openAt("/companies/alpha/ask");
    fireEvent.click(await screen.findByRole("button", { name: "How much were capital expenditures?" }));
    await screen.findByTestId("found-passage");
    expect(screen.getByLabelText("Ask a question about this filing")).toHaveValue("How much were capital expenditures?");
    expect(screen.getByText("Asked this visit")).toBeInTheDocument();
    expect(fn.mock.calls.filter((c) => c[0] === "/api/ask")).toHaveLength(1);
  });

  it("copies the quote with its citation and offers to add it to a case", async () => {
    mockApi();
    const writeText = vi.fn(() => Promise.resolve());
    vi.stubGlobal("navigator", { ...window.navigator, clipboard: { writeText } });
    openAt("/companies/alpha/ask");
    await ask("cash flow");
    const found = await screen.findByTestId("found-passage");
    fireEvent.click(within(found).getByRole("button", { name: "Copy quote with citation" }));
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining(`"${PASSAGE}"\n\nAlpha Inc., FY2014, MD&A (Item 7) text, file a.htm (CIK 1), characters 100-150`));
    fireEvent.click(within(found).getByRole("button", { name: "Add to a case" }));
    expect(await within(found).findByRole("group", { name: "Add to investigation" })).toBeInTheDocument();
  });

  it("will not send a question that is too short, and reports a failure", async () => {
    const fn = mockApi({ "/ask": () => json({}, 500) });
    openAt("/companies/alpha/ask");
    fireEvent.change(await screen.findByLabelText("Ask a question about this filing"), { target: { value: " a " } });
    expect(screen.getByRole("button", { name: "Find evidence" })).toBeDisabled();
    await ask("cash flow");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(fn.mock.calls.filter((c) => c[0] === "/api/ask")).toHaveLength(1);
  });

  it("opens the evidence explorer at the linked passage", async () => {
    mockApi();
    openAt("/companies/alpha/evidence?passage=2");
    const all = await screen.findAllByTestId("indexed-passage");
    expect(all).toHaveLength(3); // the full text, not only the ranked passages
    expect(screen.getByRole("region", { name: "Selected passage" })).toHaveTextContent("Passage 2");
  });

  it("lists companies to ask about and marks the tool in the menu", async () => {
    mockApi();
    openAt("/ask");
    const link = await screen.findByRole("link", { name: /Alpha Inc\./ });
    expect(link).toHaveAttribute("href", "/companies/alpha/ask");
    fireEvent.click(link);
    await screen.findByLabelText("Ask a question about this filing");
    expect(document.title).toBe("Ask the filing · VERITAS");
    expect(screen.getAllByRole("link", { current: "page" }).map((l) => l.getAttribute("href"))).toEqual(["/ask"]);
  });

  it("asks for an analysis before searching the current one", async () => {
    mockApi();
    openAt("/ask/current");
    expect(await screen.findByText("No analysis yet")).toBeInTheDocument();
  });
});
