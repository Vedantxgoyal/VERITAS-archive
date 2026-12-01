import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { CompanyInvestigation, CompanyProfile, CompanyRow, DetailFactor, Overview } from "./lib/types";

const row = (id: string, over: Partial<CompanyRow> = {}): CompanyRow => ({
  id, name: `Company ${id}`, real: true, fiscal_year: 2014, description: "", tags: [], cik: 111, total_assets: 100,
  risk_level: "Low", fusion_percentile: 10, financial_percentile: 11, nlp_percentile: 12, unscored_reason: null, ...over,
});

const ROWS: CompanyRow[] = [
  row("alpha", { name: "Alpha Inc.", total_assets: 500, risk_level: "High", fusion_percentile: 99.4 }),
  row("beta", { name: "Beta Corp.", total_assets: 900, risk_level: "Medium", fusion_percentile: 85 }),
  row("gamma", { name: "Gamma (synthetic)", real: false, fiscal_year: null, cik: null, total_assets: 50 }),
  row("delta", { name: "Delta (synthetic)", real: false, cik: null, risk_level: null, fusion_percentile: null, unscored_reason: "Too little input." }),
];

const OVERVIEW: Overview = {
  model: { loaded: true, version: "veritas-fusion-v1" },
  companies: { total: 4, real: 2, fictional: 2 },
  distribution: { real: { Low: 0, Medium: 1, High: 1, Unscored: 0 }, fictional: { Low: 1, Medium: 0, High: 0, Unscored: 1 } },
  profiles: { available: true, companies: 2, firm_years: 30, scored: 12, in_sample: 7, unused: 5, withheld: 9, scores_current: true },
  cases: {
    total: 3, open: 1, in_review: 1, closed: 1, high_active: 1,
    recent: [{ id: 5, title: "Check Alpha", company: "Alpha Inc.", status: "in_review", risk_level: "High", fusion_percentile: 99.4, fiscal_year: 2014, created_at: "2026-11-30T10:00:00+00:00", updated_at: "2026-12-01T09:30:00+00:00" }],
  },
};

const factor = (feature: string, category: string, contribution: number, over: Partial<DetailFactor> = {}): DetailFactor => ({
  feature, label: `Label ${feature}`, group: "g", category, contribution, value: 1.5, standardised_value: 0.5,
  training_median: 1, training_low: 0, training_high: 2, estimated: false, clipped: false, ...over,
});

const DETAIL: CompanyInvestigation = {
  company: ROWS[0],
  request: { financial_features: { at: 500 }, mda_text: "Management discussion." },
  result: {
    financial_score: -4, nlp_score: -1, fusion_score: -3, financial_percentile: 90, nlp_percentile: 40, fusion_percentile: 99.4,
    score_type: "logit", risk_level: "High", model_agreement: { label: "disagree", percentile_gap: 50, note: "ranks differ" },
    top_financial_factors: [], top_text_signals: [{ term: "credit facility", contribution: 0.03, direction: "raises risk" }],
    text_contribution_to_fusion: 0.2,
    trace: { financial_features_total: 49, financial_features_imputed: 4, financial_features_clipped: 1, text_characters: 6000, vocabulary_size: 50000, vocabulary_terms_matched: 812, previous_year_supplied: true, ratios_supplied: 0 },
    timing_ms: 10, warnings: ["4 features estimated"], limitations: ["Research prototype."], model_version: "veritas-fusion-v1",
  },
  investigation: {
    source: { company: "Alpha Inc.", description: "Real.", fiscal_year: 2014, filing: { cik: 111, filename: "111_2014.htm", section: "Item 7" }, text_characters: 6000, text_sha256: "ab" },
    reasons: { groups: [], intercept: -5, fusion_score: -3, note: "Exact." },
    factors: [factor("log_at", "Size", 1.5, { clipped: true }), factor("dsri", "Accruals", -0.25, { value: null, estimated: true }), factor("dch_wc", "Accruals", 0.05)],
    passages: { passages_total: 0, term_total: 0, generic_total: 0, generic_rule: "", method: "", raising: [], lowering: [] },
    peers: { available: true, reason: null, fiscal_year: 2014, peers: 57, definition: "Same year, similar size.", features: [
      { feature: "reoa", label: "Retained earnings / assets", value: 0.4, peer_median: 0.2, percentile: 81.2, peers_with_value: 50, peers_missing: 7 },
      { feature: "bm", label: "Book-to-market", value: 0.1, peer_median: null, percentile: null, peers_with_value: 5, peers_missing: 52 },
    ] },
  },
};

const facts = { total_assets: 1234, sales: 900, net_income: -5, cash: null, long_term_debt: null, common_equity: null };
const score = { fusion_score: -4, fusion_percentile: 88, financial_percentile: 80, nlp_percentile: 70, risk_level: "Medium" as const };
const PROFILE: CompanyProfile = {
  id: "alpha", name: "Alpha Inc.", scores_current: true,
  years: [
    { fiscal_year: 2001, period: "training", status: "in_sample", note: "Used to fit the model.", facts, score },
    { fiscal_year: 2005, period: "test", status: "withheld", note: "Research test year.", facts, score: null },
    { fiscal_year: 2013, period: "after", status: "unused", note: "Never used.", facts, score: { ...score, fusion_percentile: 99.1 } },
  ],
};

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

function mockApi(overrides: Record<string, () => Promise<Response>> = {}) {
  const routes: Record<string, () => Promise<Response>> = {
    "/health": () => json({ status: "ok", model_loaded: true }),
    "/demos": () => json({ disclaimer: "d", companies: [] }),
    "/overview": () => json(OVERVIEW),
    "/companies": () => json({ companies: ROWS }),
    "/companies/alpha/investigation": () => json(DETAIL),
    "/profiles/alpha": () => json(PROFILE),
    ...overrides,
  };
  const fn = vi.fn((url: string, init?: RequestInit) => {
    void init;
    return (routes[url.replace("/api", "")] ?? (() => json({ detail: "unknown company" }, 404)))();
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

const openAt = (path: string) => {
  window.history.pushState({}, "", path);
  return render(<App />);
};
const names = () => screen.getAllByTestId("company-row").map((r) => within(r).getByRole("link").textContent);

describe("overview, company search and company workspace", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows the overview figures from the API and opens the companies of a chosen level", async () => {
    mockApi();
    openAt("/");
    const figures = await screen.findByTestId("overview-figures");
    expect(within(figures).getByRole("link", { name: /Example companies\s*4\s*2 real, 2 fictional/ })).toBeInTheDocument();
    expect(within(figures).getByRole("link", { name: /Company-years scored\s*12\s*of 30.*9 research test years withheld/ })).toBeInTheDocument();
    expect(within(figures).getByRole("link", { name: /Open investigations\s*2/ })).toBeInTheDocument();
    expect(within(figures).getByRole("link", { name: "Check Alpha" })).toHaveAttribute("href", "/cases/5");
    fireEvent.click(within(within(figures).getByRole("group", { name: "Real companies by risk level" })).getByRole("link", { name: "High 1" }));
    expect(window.location.search).toBe("?kind=real&level=High");
    expect(await screen.findByTestId("company-search")).toBeInTheDocument();
    expect(names()).toEqual(["Alpha Inc."]);
  });

  it("keeps the introduction when the figures cannot be loaded, and retries", async () => {
    let calls = 0;
    mockApi({ "/overview": () => (++calls === 1 ? json({}, 500) : json(OVERVIEW)) });
    openAt("/");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Analyze a filing" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByTestId("overview-figures")).toBeInTheDocument();
  });

  it("searches, filters and sorts companies, with unscored ones last", async () => {
    mockApi();
    openAt("/companies");
    await screen.findByTestId("company-search");
    expect(names()).toEqual(["Alpha Inc.", "Beta Corp.", "Delta", "Gamma"]);
    fireEvent.click(screen.getByRole("button", { name: /^Fusion percentile/ }));
    expect(names()).toEqual(["Alpha Inc.", "Beta Corp.", "Gamma", "Delta"]);
    fireEvent.click(screen.getByRole("button", { name: /^Fusion percentile/ }));
    expect(names()).toEqual(["Gamma", "Beta Corp.", "Alpha Inc.", "Delta"]);
    fireEvent.change(screen.getByLabelText("Kind of company"), { target: { value: "fictional" } });
    expect(names()).toEqual(["Gamma", "Delta"]);
    fireEvent.change(screen.getByLabelText("Risk level"), { target: { value: "Unscored" } });
    expect(names()).toEqual(["Delta"]);
    fireEvent.change(screen.getByLabelText("Search companies by name"), { target: { value: "zzz" } });
    expect(screen.getByText(/No company matches/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(names()).toHaveLength(4);
  });

  it("shows a company's facts without inventing missing ones, and saves the exact request once", async () => {
    const fn = mockApi({ "/cases": () => json({ id: 9, cases: [] }, 201) });
    openAt("/companies/alpha");
    expect(await screen.findByRole("heading", { level: 1, name: "Alpha Inc." })).toBeInTheDocument();
    expect(screen.getByTestId("company-level")).toHaveTextContent("High risk rank");
    expect(screen.getByText("Ticker").parentElement).toHaveTextContent("Not available");
    expect(screen.getByText("Industry").parentElement).toHaveTextContent("Not available");
    expect(screen.getByText("Financial coverage").parentElement).toHaveTextContent("45 of 49 features; 4 estimated, 1 clipped");
    fireEvent.click(screen.getByRole("button", { name: "Save case" }));
    expect(await screen.findByRole("link", { name: "Saved as case 9. Open it" })).toHaveAttribute("href", "/cases/9");
    const sent = fn.mock.calls.find((c) => c[0] === "/api/cases" && c[1]?.method === "POST");
    expect(JSON.parse(sent![1]!.body as string)).toEqual({ request: DETAIL.request });
    fireEvent.click(screen.getByRole("link", { name: "All companies" }));
    fireEvent.click(await screen.findByRole("link", { name: "Alpha Inc." }));
    expect(await screen.findByRole("link", { name: "Saved as case 9. Open it" })).toBeInTheDocument();
  });

  it("explains the drivers by group, with estimated and clipped values marked", async () => {
    mockApi();
    openAt("/companies/alpha?tab=drivers");
    const accruals = await screen.findByTestId("group-Accruals");
    expect(accruals).toHaveTextContent("Accruals (2)");
    expect(accruals).toHaveTextContent("-0.200");
    expect(within(accruals).queryByText("Label dsri")).not.toBeInTheDocument();
    fireEvent.click(within(accruals).getByRole("button", { name: /Accruals/ }));
    expect(within(accruals).getByText("estimated")).toBeInTheDocument();
    expect(within(accruals).getByText(/the training median was used/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Open all groups" }));
    expect(within(screen.getByTestId("group-Size")).getByText("clipped")).toBeInTheDocument();
    expect(screen.getByText('"credit facility"')).toBeInTheDocument();
  });

  it("moves between tabs with the keyboard and shows peer sample sizes", async () => {
    mockApi();
    openAt("/companies/alpha");
    const summary = await screen.findByRole("tab", { name: "Summary" });
    fireEvent.keyDown(summary, { key: "End" });
    expect(window.location.search).toBe("?tab=peers");
    const peers = screen.getByTestId("peers");
    expect(peers).toHaveTextContent("57 peers in FY2014");
    expect(peers).toHaveTextContent("50 with a value, 7 missing");
    expect(peers).toHaveTextContent("Too few peers have this value");
    expect(within(peers).getByRole("img", { name: "Retained earnings / assets: peer percentile 81" })).toBeInTheDocument();
  });

  it("shows history with research periods and never gives a withheld year a score", async () => {
    mockApi();
    openAt("/companies/alpha?tab=history");
    const fitted = await screen.findByTestId("year-2001");
    expect(fitted).toHaveTextContent("Training");
    expect(fitted).toHaveTextContent("In-sample");
    expect(fitted).toHaveTextContent("88 (Medium)");
    const held = screen.getByTestId("year-2005");
    expect(held).toHaveTextContent("Test");
    expect(held).toHaveTextContent("Withheld");
    expect(held).not.toHaveTextContent("Medium");
    const chart = screen.getByTestId("history-chart");
    expect(chart.querySelectorAll("circle")).toHaveLength(2);
    expect(chart.querySelector("polyline")).toBeNull();
    fireEvent.click(within(chart).getByRole("button", { name: "FY2005: Withheld, no score" }));
    expect(chart).toHaveTextContent("FY2005 (test period). No score. Research test year.");
  });

  it("offers no history for a fictional example and does not ask for it", async () => {
    const fn = mockApi({ "/companies/gamma/investigation": () => json({ ...DETAIL, company: ROWS[2] }) });
    openAt("/companies/gamma?tab=history");
    expect(await screen.findByText("No history")).toBeInTheDocument();
    expect(fn.mock.calls.some((c) => String(c[0]).includes("/profiles/"))).toBe(false);
  });

  it("says when a company does not exist", async () => {
    mockApi();
    openAt("/companies/nobody");
    expect(await screen.findByRole("alert")).toHaveTextContent("unknown company");
    expect(screen.getByRole("link", { name: "All companies" })).toBeInTheDocument();
  });
});
