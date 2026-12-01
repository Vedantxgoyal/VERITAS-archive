import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { joined } from "./features/compare/HistoryView";
import type { CompanyRow, CompareCompany, Comparison, ProfileYear } from "./lib/types";

const row = (id: string, name: string, over: Partial<CompanyRow> = {}): CompanyRow => ({
  id, name, real: true, fiscal_year: 2014, description: "", tags: [], cik: 1, total_assets: 100,
  risk_level: "Low", fusion_percentile: 10, financial_percentile: 11, nlp_percentile: 12, unscored_reason: null, ...over,
});
const ROWS = [
  row("alpha", "Alpha Inc.", { total_assets: 900, risk_level: "High", fusion_percentile: 99.4, nlp_percentile: 5 }),
  row("beta", "Beta Corp.", { total_assets: 300, risk_level: "Medium", fusion_percentile: 85, nlp_percentile: 90 }),
  row("gamma", "Gamma (synthetic)", { real: false, fiscal_year: null, cik: null, total_assets: 50 }),
  ...["d", "e", "f", "g"].map((id) => row(id, `Extra ${id.toUpperCase()}`)),
];

const facts = (n: number | null) => ({ total_assets: n, sales: 10, net_income: 1, cash: null, long_term_debt: null, common_equity: null });
const year = (fiscal_year: number, status: string, pct: number | null, assets: number | null = 100): ProfileYear => ({
  fiscal_year, status, period: "training", note: `note ${status}`, facts: facts(assets),
  score: pct === null ? null : { fusion_score: 0, fusion_percentile: pct, financial_percentile: 1, nlp_percentile: 1, risk_level: "Low" },
});
const HISTORY = [year(2000, "in_sample", 50), year(2001, "in_sample", 60), year(2002, "withheld", null), year(2003, "unused", 70), year(2005, "unused", 80)];

const stats = { percentile: 81.4, p10: 0, p25: 1, median: 2, p75: 3, p90: 4, with_value: 40, missing: 2 };
const company = (r: CompanyRow, over: Partial<CompareCompany>): CompareCompany => ({
  ...r,
  values: { reoa: { value: 2.5, estimated: false, clipped: false, peer: stats }, EBIT: { value: null, estimated: true, clipped: false, peer: null } },
  peers: { available: true, reason: null, fiscal_year: 2014, peers: 42, definition: "Same fiscal year, similar size." },
  history: HISTORY, ...over,
});
const COMPARISON: Comparison = {
  companies: [
    company(ROWS[0], {}),
    company(ROWS[2], {
      values: { reoa: { value: -1, estimated: false, clipped: true, peer: null }, EBIT: { value: 0.1, estimated: false, clipped: false, peer: null } },
      peers: { available: false, reason: "The fiscal year is unknown.", fiscal_year: null, peers: 0, definition: "Same fiscal year, similar size." },
      history: null,
    }),
  ],
  features: [
    { feature: "EBIT", label: "EBIT ratio", category: "Profitability" },
    { feature: "reoa", label: "Retained earnings / assets", category: "Profitability" },
  ],
  notes: ["Industry is not available."],
};

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

function mockApi(overrides: Record<string, () => Promise<Response>> = {}) {
  const routes: Record<string, () => Promise<Response>> = {
    "/health": () => json({ status: "ok", model_loaded: true }),
    "/demos": () => json({ disclaimer: "d", companies: [] }),
    "/companies": () => json({ companies: ROWS }),
    "/compare?ids=alpha,gamma": () => json(COMPARISON),
    ...overrides,
  };
  const fn = vi.fn((url: string) => (routes[url.replace("/api", "")] ?? (() => json({ detail: "unknown company: x" }, 404)))());
  vi.stubGlobal("fetch", fn);
  return fn;
}
const openAt = (path: string) => {
  window.history.pushState({}, "", path);
  return render(<App />);
};
const ranked = () => screen.getAllByTestId("ranking-row").map((r) => within(r).getByRole("link").textContent);

describe("comparison", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("ranks all companies from one request and re-ranks by column", async () => {
    const fn = mockApi();
    openAt("/compare");
    await screen.findByTestId("ranking");
    expect(ranked().slice(0, 2)).toEqual(["Alpha Inc.", "Beta Corp."]);
    fireEvent.click(screen.getByRole("button", { name: /^Text/ }));
    expect(ranked()[0]).toBe("Beta Corp.");
    expect(fn.mock.calls.filter((c) => String(c[0]).includes("/predict"))).toHaveLength(0);
    expect(fn.mock.calls.filter((c) => c[0] === "/api/companies")).toHaveLength(1);
  });

  it("chooses companies by search, list and chart, up to six, and keeps them in the address", async () => {
    mockApi();
    openAt("/compare");
    await screen.findByTestId("ranking");
    fireEvent.change(screen.getByLabelText("Add a company to compare"), { target: { value: "alp" } });
    fireEvent.click(screen.getByRole("button", { name: /^\+ Alpha Inc\./ }));
    expect(window.location.search).toContain("ids=alpha");
    fireEvent.click(screen.getByRole("button", { name: "Add Beta Corp." }));
    fireEvent.click(document.querySelector('[data-point="gamma"]')!);
    for (const name of ["Extra D", "Extra E", "Extra F"]) fireEvent.click(screen.getByRole("button", { name: `Add ${name}` }));
    expect(new URLSearchParams(window.location.search).get("ids")).toBe("alpha,beta,gamma,d,e,f");
    expect(screen.getByRole("button", { name: "Add Extra G" })).toBeDisabled();
    expect(screen.getByLabelText("Add a company to compare")).toBeDisabled();
    fireEvent.click(within(screen.getByTestId("company-picker")).getByRole("button", { name: "Remove Beta Corp." }));
    expect(new URLSearchParams(window.location.search).get("ids")).toBe("alpha,gamma,d,e,f");
  });

  it("asks for two companies before comparing", async () => {
    const fn = mockApi();
    openAt("/compare?ids=alpha&tab=scores");
    expect(await screen.findByText("Choose at least two companies")).toBeInTheDocument();
    expect(fn.mock.calls.some((c) => String(c[0]).includes("/compare?"))).toBe(false);
  });

  it("shows ranks with the peer method, sample sizes and a mixing warning", async () => {
    mockApi();
    openAt("/compare?ids=alpha,gamma");
    const scores = await screen.findByTestId("scores");
    expect(within(scores).getByRole("group", { name: "Financial (logistic regression)" })).toHaveTextContent("Alpha Inc.11");
    const method = screen.getByTestId("peer-method");
    expect(method).toHaveTextContent("Same fiscal year, similar size.");
    expect(method).toHaveTextContent("42");
    expect(method).toHaveTextContent("The fiscal year is unknown.");
    expect(method).toHaveTextContent("Industry is not available.");
    expect(within(method).getByRole("note")).toHaveTextContent("Real and fictional companies are mixed");
  });

  it("compares ratios, marking missing and clipped values and missing peers", async () => {
    mockApi();
    openAt("/compare?ids=alpha,gamma&tab=ratios");
    const table = await screen.findByTestId("ratios");
    const ebit = within(table).getByRole("button", { name: "EBIT ratio" }).closest("tr")!;
    expect(ebit).toHaveTextContent("missing");
    const reoa = within(table).getByRole("button", { name: "Retained earnings / assets" });
    expect(reoa.closest("tr")).toHaveTextContent("2.5P81-1clipped-");
    fireEvent.click(reoa);
    const spread = screen.getByTestId("distribution");
    expect(spread).toHaveTextContent("peer percentile 81 · median 2 · 40 with a value, 2 missing");
    expect(spread).toHaveTextContent("value -1 · no peer comparison");
  });

  it("draws lines only between consecutive years of the same kind and leaves withheld years blank", async () => {
    mockApi();
    openAt("/compare?ids=alpha,gamma&tab=history");
    const chart = await screen.findByTestId("history-compare");
    const segments = () => [...chart.querySelectorAll("[data-segment]")].map((s) => s.getAttribute("data-segment"));
    expect(segments()).toEqual(["2000-2001"]);
    expect(chart.querySelectorAll("circle")).toHaveLength(4);
    expect(screen.getByTestId("compare-year-2002")).toHaveTextContent("withheld");
    expect(chart).toHaveTextContent("No profile: Gamma.");
    // reported figures exist in withheld years too, but a year absent from the data still breaks the line
    fireEvent.change(screen.getByLabelText("Measure over time"), { target: { value: "total_assets" } });
    expect(segments()).toEqual(["2000-2001", "2001-2002", "2002-2003"]);
    fireEvent.click(within(chart).getByRole("button", { name: /Alpha Inc\./ }));
    expect(chart.querySelectorAll("circle")).toHaveLength(0);
  });

  it("never joins a score across years of different kinds", () => {
    expect(joined(year(2000, "in_sample", 1), year(2001, "unused", 2), "percentile")).toBe(false);
    expect(joined(year(2000, "in_sample", 1), year(2002, "in_sample", 2), "percentile")).toBe(false);
    expect(joined(year(2000, "unused", 1), year(2001, "unused", 2), "percentile")).toBe(true);
  });

  it("plots the chosen measures and names the companies that cannot be plotted", async () => {
    mockApi();
    openAt("/compare?ids=alpha,gamma&tab=scatter");
    const scatter = await screen.findByTestId("scatter");
    expect(scatter.querySelectorAll("[data-point]")).toHaveLength(2);
    fireEvent.change(within(scatter).getByLabelText("Up"), { target: { value: "EBIT" } });
    expect(scatter.querySelectorAll("[data-point]")).toHaveLength(1);
    expect(scatter).toHaveTextContent("Not plotted, a value is missing: Alpha Inc..");
  });

  it("reports an unknown company and lets the choice be cleared", async () => {
    mockApi();
    openAt("/compare?ids=alpha,nobody");
    expect(await screen.findByRole("alert")).toHaveTextContent("unknown company");
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(await screen.findByTestId("ranking")).toBeInTheDocument();
  });
});
