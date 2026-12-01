import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { DemosResponse, Evidence, Investigation, PredictResponse, SystemInfo } from "./lib/types";

const TEXT = "Management discussion and analysis for a fictional company. ".repeat(10);
const DEMOS: DemosResponse = {
  disclaimer: "All companies are fictional and synthetic: inputs only.",
  companies: Array.from({ length: 12 }, (_, i) => ({
    id: `co-${i}`,
    name: `Example Co ${i} (synthetic)`,
    description: `Profile number ${i}`,
    tags: ["tag-a", "tag-b"],
    financial_features: { at: 900 + i, sale: 800 + i, rect: 100 + i },
    previous_year_features: { at: 850 + i, sale: 750 + i },
    mda_text: TEXT + i,
    ...(i === 3 ? { supplied_ratios: { dch_rec: 0.2, soft_assets: 0.85 } } : {}),
  })),
};

const result = (pct: number, level: PredictResponse["risk_level"] = "Low"): PredictResponse => ({
  financial_score: -4.9, nlp_score: -1.6, fusion_score: -5.17,
  financial_percentile: 65.3, nlp_percentile: 14.8, fusion_percentile: pct,
  score_type: "uncalibrated logit", risk_level: level,
  model_agreement: { label: "disagree", percentile_gap: 50.5, note: "ranks differ" },
  top_financial_factors: [{ feature: "log_at", label: "Firm size (log total assets)", value: 6.8, standardised_value: 0.5, contribution: 0.62, direction: "raises risk" }],
  top_text_signals: [{ term: "credit facility", contribution: 0.03, direction: "raises risk" }],
  text_contribution_to_fusion: -0.12,
  trace: { financial_features_total: 49, financial_features_imputed: 15, financial_features_clipped: 0, text_characters: 640, vocabulary_size: 50000, vocabulary_terms_matched: 88, previous_year_supplied: true, ratios_supplied: 0 },
  timing_ms: 12.4, warnings: ["15 of 49 financial features could not be computed"],
  limitations: ["Research prototype.", "Scores are not calibrated probabilities."], model_version: "veritas-fusion-v1",
});

const SYSTEM: SystemInfo = {
  api: { status: "ok", python: "3.12.3", uptime_s: 120, requests_served: 7, last_predict_ms: 14.2, model_load_s: 3.1, error: null },
  model: { version: "veritas-fusion-v1", created_at: "2026-10-07", artifact_bytes: 1558078, artifact_sha256: "abcd1234abcd1234", fit_set: { stage: "final", rows: 28579, positives: 209 }, sklearn: "1.5.2", financial_features: 49, model_inputs: 58, vocabulary_terms: 50000, fusion_form: "features", equivalence_check_max_abs_diff: 2e-15 },
  pipeline: [{ step: "Validate input", detail: "schema" }, { step: "Fusion", detail: "logistic regression" }],
  research: { test: { pr_auc: { baseline1: 0.0174, baseline2_nlp: 0.018, fusion: 0.0188 }, fusion_minus_financial: { delta: 0.0014, ci95: [0.0, 0.007] } },
              late: { pr_auc: { baseline1: 0.0118, baseline2_nlp: 0.0077, fusion: 0.0113 }, fusion_minus_financial: { delta: -0.0005, ci95: [-0.0022, 0.0006] } } },
  notes: ["Nothing you enter is stored unless you save it as a case."],
};

const bins = (top: number) => Array.from({ length: 8 }, (_, i) => ({ n: 100, positives: i, mean_predicted: ((i + 1) / 8) * top, observed_rate: i / 100, ci95: [Math.max(0, i / 100 - 0.01), i / 100 + 0.01] as [number, number] }));
const model = (top: number) => ({ brier: 0.00904, brier_ci95: [0.007, 0.011], brier_skill_vs_train_prevalence: 0.0, mean_predicted: 0.0098, observed_rate: 0.0091, reliability: bins(top) });
const band = (name: string, k: number) => ({ band: name, rows: 1000 * k, positives: 10 * k, prevalence: 0.01 * k, share_flagged: 0.02 * k, positives_caught: k, roc_auc_financial: 0.6, roc_auc_nlp: null, roc_auc_fusion: 0.62 });
const period = (positives: number): Evidence["periods"]["test"] => ({
  rows: 15901, positives, prevalence: positives / 15901, reference_brier_train_prevalence: 0.00904, train_prevalence: 0.0068,
  models: { financial: model(0.03), nlp: model(0.5), fusion: model(0.033) },
  gain: { fractions: [0.05, 0.5, 1], random: [0.05, 0.5, 1], models: { financial: [0.15, 0.6, 1], nlp: [0.12, 0.55, 1], fusion: [0.14, 0.6, 1] } },
  capture_at_5pct: { positives, both_financial_and_text: 8, financial_only: 14, text_only: 10, neither: positives - 32, fusion: { tp: 21, fp: 775, fn: positives - 21, flagged: 796 } },
  by_size: [band("Smallest (under $35M)", 1), band("Largest (over $450M)", 4)],
  by_text_length: [band("Shortest (under 16k chars)", 1), band("Longest (over 36k chars)", 4)],
  by_year: [{ fyear: 2004, rows: 3000, positives: 30, prevalence: 0.01, pr_auc_financial: 0.02, pr_auc_nlp: 0.02, pr_auc_fusion: 0.02, roc_auc_financial: 0.69, roc_auc_nlp: 0.68, roc_auc_fusion: 0.69 }],
  disagreement: { share_of_rows: 0.12, prevalence_when_disagree: 0.0084, prevalence_when_agree: 0.0092, positives_in_disagreement: 16 },
  top_ranked: Array.from({ length: 10 }, (_, i) => ({ rank: i + 1, gvkey: 1000 + i, fyear: 2005, known_case: i === 3, fusion_percentile: 99.9 - i * 0.01 })),
});
const EVIDENCE: Evidence = { scored_anything: false, probability_definition: "sigmoid of logit", brier_reference: "training prevalence", periods: { test: period(145), late: period(53) }, unavailable: ["Industry breakdown is not available."], caveats: ["Exploratory analysis of frozen models."] };

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

function mockApi(overrides: Record<string, () => Promise<Response>> = {}) {
  const fn = vi.fn((url: string) => {
    const path = url.replace("/api", "");
    if (overrides[path]) return overrides[path]();
    if (path === "/health") return json({ status: "ok", model_loaded: true });
    if (path === "/demos") return json(DEMOS);
    if (path === "/predict") return json(result(57.2));
    if (path === "/system") return json(SYSTEM);
    if (path === "/evidence") return json(EVIDENCE);
    return json({}, 404);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

const predictCalls = (fn: ReturnType<typeof vi.fn>) => fn.mock.calls.filter((c) => String(c[0]).endsWith("/predict"));
const gallery = () => screen.findAllByRole("listitem");
const goto = (name: string) => fireEvent.click(screen.getByRole("link", { name }));
/** Renders the app at an address (most tests start on the analyze page). */
const openAt = (path = "/analyze") => {
  window.history.pushState({}, "", path);
  return render(<App />);
};

describe("App", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows evidence for exactly the analysed request, with highlighted passages and the peer reason", async () => {
    const inv: Investigation = {
      source: { company: "Example Co 0 (synthetic)", description: "Fictional, synthetic example.", fiscal_year: null, filing: null, text_characters: 600, text_sha256: "ab" },
      reasons: { groups: [{ group: "Company size", contribution: 0.6, share_of_movement: 0.8 }], intercept: -5.7, fusion_score: -5.17, note: "Exact groups." },
      factors: [],
      passages: { passages_total: 3, term_total: 0.2, generic_total: 0.1, generic_rule: "Rule.", method: "Approximation: text.", lowering: [],
        raising: [{ index: 2, start: 10, end: 40, text: "\u{1F4C8} new credit facility signed", contribution: 0.05, contribution_with_generic_terms: 0.06, terms: [{ term: "credit facility", contribution: 0.05, count: 1 }], highlights: [[6, 21]] }] },
      peers: { available: false, reason: "The fiscal year is unknown.", fiscal_year: null, peers: 0, definition: "Same year.", features: [] },
    };
    const fn = mockApi({ "/investigate": () => json({ result: result(57.2), investigation: inv }) });
    openAt();
    fireEvent.click((await gallery())[0]);
    fireEvent.click(await screen.findByRole("button", { name: "Show the evidence" }));
    const passage = await screen.findByTestId("passage");
    expect(passage.querySelector("mark")?.textContent).toBe("credit facility");
    expect(screen.getByText(/The fiscal year is unknown/)).toBeInTheDocument();
    const sent = (path: string) => fn.mock.calls.filter((c) => String(c[0]).endsWith(path)).map((c) => (c as unknown as [string, RequestInit])[1].body);
    expect(sent("/investigate")).toEqual(sent("/predict"));
  });

  it("saves a case, closes it and reopens it", async () => {
    let current: Record<string, unknown> = {
      id: 7, title: "Example Co 0", company: "Example Co 0 (synthetic)", status: "open", risk_level: "Low", fusion_percentile: 57.2,
      created_at: "2026-11-30T10:00:00+00:00", updated_at: "2026-11-30T10:00:00+00:00", notes: "", model_changed: false,
      request: { financial_features: { at: 900 }, mda_text: TEXT },
      snapshot: { ...result(57.2), fiscal_year: null, real: false, matched_example: false },
    };
    const fallback = mockApi();
    const changes: unknown[] = [];
    vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => {
      const path = url.replace("/api", "");
      if (path === "/cases" && init?.method === "POST") return json(current, 201);
      if (path === "/cases") return json({ cases: [current] });
      if (path === "/cases/7" && init?.method === "PATCH") {
        const change = JSON.parse(init.body as string);
        changes.push(change);
        current = { ...current, ...change, updated_at: `2026-11-30T10:0${changes.length}:00+00:00` };
        return json(current);
      }
      if (path === "/cases/7") return json(current);
      return fallback(url);
    }));
    openAt();
    fireEvent.click((await gallery())[0]);
    fireEvent.click(await screen.findByRole("button", { name: "Save case" }));
    fireEvent.click(await screen.findByRole("button", { name: "Saved as case 7. Open cases" }));
    fireEvent.click(await screen.findByRole("button", { name: /Example Co 0 Open/ }));
    fireEvent.change(await screen.findByLabelText("Notes"), { target: { value: "Check receivables." } });
    fireEvent.click(screen.getByRole("button", { name: "Close case" }));
    const reopen = await screen.findByRole("button", { name: "Reopen case" });
    expect(screen.getByLabelText("Notes")).toBeDisabled();
    expect(screen.getByLabelText("Notes")).toHaveValue("Check receivables.");
    expect(changes[0]).toEqual({ title: "Example Co 0", notes: "Check receivables.", status: "closed" });
    fireEvent.click(reopen);
    await screen.findByRole("button", { name: "Close case" });
    expect(screen.getByLabelText("Notes")).not.toBeDisabled();
    expect(changes[1]).toEqual({ status: "open" });
    fireEvent.click(screen.getByRole("button", { name: "Open in Analyze" }));
    await screen.findByTestId("results");
    expect(screen.getByLabelText("MD&A text (Item 7)")).toHaveValue(TEXT);
  });

  it("marks in-sample and withheld years in a company profile", async () => {
    const facts = { total_assets: 1234, sales: 900, net_income: -5, cash: null, long_term_debt: null, common_equity: null };
    const score = { fusion_score: -4, fusion_percentile: 88, financial_percentile: 80, nlp_percentile: 70, risk_level: "Medium" };
    mockApi({
      "/profiles": () => json({ companies: [{ id: "real-x", name: "Real Co Inc.", years: 2, first_year: 2001, last_year: 2005 }] }),
      "/profiles/real-x": () => json({ id: "real-x", name: "Real Co Inc.", scores_current: true, years: [
        { fiscal_year: 2001, status: "in_sample", note: "Used to fit the model.", facts, score },
        { fiscal_year: 2005, status: "withheld", note: "Research test year.", facts, score: null },
      ] }),
    });
    openAt();
    goto("Company search");
    const fitted = await screen.findByTestId("year-2001");
    expect(fitted).toHaveTextContent("In-sample");
    expect(fitted).toHaveTextContent("88 (Medium)");
    const held = screen.getByTestId("year-2005");
    expect(held).toHaveTextContent("Withheld");
    expect(held).not.toHaveTextContent("Medium");
    expect(screen.getByText("Research test year.")).toBeInTheDocument();
  });

  it("offers at least ten example companies, labelled fictional", async () => {
    mockApi();
    openAt();
    expect((await gallery()).length).toBeGreaterThanOrEqual(10);
    expect(screen.getByText(/fictional and synthetic/)).toBeInTheDocument();
  });

  it("clicking an example fills the form and runs the real prediction in one step", async () => {
    const fn = mockApi();
    openAt();
    fireEvent.click((await gallery())[3]);
    await waitFor(() => expect(screen.getByLabelText("Total assets (current year)")).toHaveValue("903"));
    expect(screen.getByLabelText("Total assets (previous year)")).toHaveValue("853");
    expect(screen.getByLabelText("MD&A text (Item 7)")).toHaveValue(TEXT + 3);
    expect(await screen.findByTestId("results")).toBeInTheDocument();
    const body = JSON.parse((predictCalls(fn)[0][1] as RequestInit).body as string);
    expect(body.financial_features).toEqual({ at: 903, sale: 803, rect: 103 });
    expect(body.previous_year_features).toEqual({ at: 853, sale: 753 });
    expect(body.mda_text).toBe(TEXT + 3);
    expect(body.supplied_ratios).toEqual({ dch_rec: 0.2, soft_assets: 0.85 });
    expect(screen.getByLabelText("Change in receivables / avg assets (ratio)")).toHaveValue("0.2");
  });

  it("shows the returned scores, level, explanations, trace and limitations", async () => {
    mockApi();
    openAt();
    fireEvent.click((await gallery())[0]);
    await screen.findByTestId("results");
    expect(screen.getByTestId("fusion-score")).toHaveTextContent("-5.17");
    expect(screen.getByTestId("fusion-percentile")).toHaveTextContent("57");
    expect(screen.getByTestId("risk-level")).toHaveTextContent(/low risk/i);
    expect(screen.getByText("Firm size (log total assets)")).toBeInTheDocument();
    expect(screen.getByText(/credit facility/)).toBeInTheDocument();
    expect(within(screen.getByTestId("trace")).getByText(/34 of 49 built/)).toBeInTheDocument();
    expect(screen.getByTestId("timing")).toHaveTextContent("12 ms");
    expect(screen.getByRole("heading", { name: "Research Prototype" })).toBeInTheDocument();
    expect(screen.getByText(/does not establish that a company/)).toBeInTheDocument();
  });

  it("compares all examples with one live prediction per company", async () => {
    const fn = mockApi();
    openAt();
    await gallery();
    goto("Compare companies");
    fireEvent.click(screen.getByText(/Run comparison on all 12/));
    const table = await screen.findByTestId("compare");
    expect(predictCalls(fn)).toHaveLength(12);
    expect(within(table).getAllByRole("row")).toHaveLength(13);
  });

  it("validates before calling the API and highlights problems", async () => {
    const fn = mockApi();
    openAt();
    await gallery();
    fireEvent.change(screen.getByLabelText("Receivables (current year)"), { target: { value: "abc" } });
    fireEvent.click(screen.getByRole("button", { name: "Analyze filing" }));
    expect(await screen.findByText("Please provide MD&A text.")).toBeInTheDocument();
    expect(screen.getByText("Enter a number")).toBeInTheDocument();
    expect(screen.getByLabelText("Total assets (current year)")).toHaveAttribute("aria-invalid", "true");
    expect(predictCalls(fn)).toHaveLength(0);
  });

  it("shows a loading state and blocks duplicate submissions", async () => {
    let release: (r: Response) => void = () => {};
    const fn = mockApi({ "/predict": () => new Promise<Response>((res) => (release = res)) });
    openAt();
    fireEvent.click((await gallery())[0]);
    expect(await screen.findByText("Analyzing financial and textual information...")).toBeInTheDocument();
    const button = screen.getByRole("button", { name: "Analyze filing" });
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(predictCalls(fn)).toHaveLength(1);
    release(new Response(JSON.stringify(result(57.2)), { status: 200 }));
    expect(await screen.findByTestId("results")).toBeInTheDocument();
    expect(button).not.toBeDisabled();
  });

  it("explains an unreachable API", async () => {
    mockApi({ "/predict": () => Promise.reject(new TypeError("Failed to fetch")) });
    openAt();
    fireEvent.click((await gallery())[0]);
    expect(await screen.findByRole("alert")).toHaveTextContent("VERITAS API is unavailable. Start the application again with: python run_frontend.py");
    expect(screen.queryByTestId("results")).not.toBeInTheDocument();
  });

  it("shows a friendly model-loading message without server internals", async () => {
    mockApi({ "/predict": () => json({ detail: "model unavailable: FileNotFoundError: C:/secret/path.joblib" }, 503) });
    openAt();
    fireEvent.click((await gallery())[0]);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("could not be loaded");
    expect(alert).not.toHaveTextContent("secret");
  });

  it("shows real companies with their risk level and score, plus a caution that it is a rank", async () => {
    const real = { id: "real-x", name: "Real Co Inc.", real: true, fiscal_year: 2014, description: "Real public company, FY2014", tags: ["real filing"],
                   financial_features: { at: 900 }, previous_year_features: { at: 850 }, supplied_ratios: { dch_rec: 0.1 }, mda_text: TEXT };
    mockApi({ "/demos": () => json({ ...DEMOS, real_note: "Real companies are historical public filings.", companies: [...DEMOS.companies, real] }),
              "/predict": () => json(result(99.6, "High")) });
    openAt();
    expect(await screen.findByText("Real public companies")).toBeInTheDocument();
    expect(screen.getByText("Real companies are historical public filings.")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Real Co Inc.").closest("button")!);
    await screen.findByTestId("results");
    expect(screen.getByTestId("risk-level")).toHaveTextContent(/high risk/i);
    expect(screen.getByTestId("fusion-score")).toBeInTheDocument();
    expect(screen.getByTestId("real-note")).toHaveTextContent("not as an accusation");
    expect(screen.getByTestId("fusion-percentile")).toHaveTextContent("99.6");
    goto("Compare companies");
    fireEvent.click(screen.getByText(/Run comparison on all 13/));
    const table = await screen.findByTestId("compare");
    expect(within(table).getAllByText("High").length).toBeGreaterThan(0);
  });

  it("Evidence page shows calibration and error-analysis charts in plain English and can switch period", async () => {
    mockApi();
    openAt();
    goto("Model intelligence");
    const body = await screen.findByTestId("evidence-body");
    expect(within(body).getByRole("img", { name: /Reliability chart for Fusion/ })).toBeInTheDocument();
    expect(within(body).getByRole("img", { name: /Gain chart/ })).toBeInTheDocument();
    expect(within(body).getByTestId("brier")).toHaveTextContent("0.00904");
    expect(within(body).getAllByText("Cases caught").length).toBeGreaterThanOrEqual(1);
    expect(within(body).getByTestId("by-size")).toHaveTextContent("Largest (over $450M)");
    expect(within(body).getAllByText(/In plain English/).length).toBeGreaterThanOrEqual(4);
    expect(within(body).getByTestId("top-ranked")).toHaveTextContent("1 of the top 10 are known cases");
    fireEvent.click(within(body).getByRole("button", { name: "Text (NLP)" }));
    expect(within(body).getByRole("img", { name: /Reliability chart for Text/ })).toBeInTheDocument();
    expect(within(body).getByText(/inflated on purpose/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Later years 2009-2011" }));
    expect((await screen.findByTestId("evidence-body")).textContent).toContain("53");
  });

  it("shows a clear message when the analysis has not been generated", async () => {
    mockApi({ "/evidence": () => json({ detail: "analysis not generated" }, 404) });
    openAt();
    goto("Model intelligence");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("System tab is transparent about the running models, pipeline and research results", async () => {
    mockApi();
    openAt();
    goto("System status");
    const panel = await screen.findByTestId("system");
    expect(within(panel).getByText("Predictions served")).toBeInTheDocument();
    expect(within(panel).getByText("28,579 firm-years")).toBeInTheDocument();
    expect(within(panel).getByText("Validate input")).toBeInTheDocument();
    expect(within(panel).getByText(/0\.0188/)).toBeInTheDocument();
    expect(within(panel).getByText(/nothing you enter is stored unless/i)).toBeInTheDocument();
  });

  it("opens on the overview with the risk statement, no invented numbers, and working links", () => {
    mockApi();
    openAt("/");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/Corporate\s*Intelligence/);
    expect(screen.getByText(/They do not establish fraud, wrongdoing, or intent/)).toBeInTheDocument();
    expect(screen.getByRole("main").textContent).not.toMatch(/\d/);
    fireEvent.click(screen.getByRole("link", { name: "Explore companies" }));
    expect(window.location.pathname).toBe("/companies");
  });

  it("shows unbuilt pages as disabled and says when an address does not exist", () => {
    mockApi();
    openAt("/nowhere");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("There is no page here.");
    for (const name of ["Evidence explorer", "Ask the filing", "Dataset & evaluation", "Settings"])
      expect(screen.getByLabelText(`${name} (not implemented)`)).toHaveAttribute("aria-disabled", "true");
    expect(screen.queryByRole("link", { name: "Settings" })).not.toBeInTheDocument();
  });

  it("keeps the result, the loaded evidence and the saved-case state when moving between pages", async () => {
    const inv: Investigation = {
      source: { company: "Example Co 0", description: "Fictional.", fiscal_year: null, filing: null, text_characters: 600, text_sha256: "ab" },
      reasons: { groups: [], intercept: -5.7, fusion_score: -5.17, note: "Exact groups." },
      factors: [],
      passages: { passages_total: 0, term_total: 0, generic_total: 0, generic_rule: "Rule.", method: "Approximation.", raising: [], lowering: [] },
      peers: { available: false, reason: "Unknown year.", fiscal_year: null, peers: 0, definition: "Same year.", features: [] },
    };
    const fn = mockApi({ "/investigate": () => json({ result: result(57.2), investigation: inv }), "/cases": () => json({ id: 3, cases: [] }, 201) });
    openAt();
    fireEvent.click((await gallery())[0]);
    fireEvent.click(await screen.findByRole("button", { name: "Show the evidence" }));
    await screen.findByText(/Unknown year/);
    fireEvent.click(screen.getByRole("button", { name: "Save case" }));
    await screen.findByRole("button", { name: "Saved as case 3. Open cases" });
    goto("About VERITAS");
    expect(screen.queryByTestId("results")).not.toBeInTheDocument();
    goto("Analyze filing");
    expect(screen.getByTestId("results")).toBeInTheDocument();
    expect(screen.getByText(/Unknown year/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Saved as case 3. Open cases" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save case" })).not.toBeInTheDocument();
    expect(predictCalls(fn)).toHaveLength(1);
  });

  it("opens a case from its address and keeps unsaved notes per case", async () => {
    const saved = (id: number) => ({
      id, title: `Case title ${id}`, company: `Company ${id}`, status: "open", risk_level: "Low", fusion_percentile: 10,
      created_at: "2026-11-30T10:00:00+00:00", updated_at: "2026-11-30T10:00:00+00:00", notes: "", model_changed: false,
      request: { financial_features: { at: 900 }, mda_text: TEXT },
      snapshot: { ...result(10), fiscal_year: null, real: false, matched_example: false },
    });
    mockApi({ "/cases": () => json({ cases: [saved(1), saved(2)] }), "/cases/1": () => json(saved(1)), "/cases/2": () => json(saved(2)) });
    openAt("/cases/1");
    fireEvent.change(await screen.findByLabelText("Notes"), { target: { value: "Half-written thought" } });
    fireEvent.click(screen.getByRole("button", { name: /Case title 2/ }));
    await screen.findByText("Case 2: Open");
    expect(window.location.pathname).toBe("/cases/2");
    expect(screen.getByLabelText("Notes")).toHaveValue("");
    goto("About VERITAS");
    goto("Investigations");
    fireEvent.click(await screen.findByRole("button", { name: /Case title 1.*Unsaved changes/ }));
    await screen.findByText("Case 1: Open");
    expect(screen.getByLabelText("Notes")).toHaveValue("Half-written thought");
    fireEvent.click(screen.getByRole("button", { name: "Discard changes" }));
    expect(screen.getByLabelText("Notes")).toHaveValue("");
    expect(screen.queryByText("Unsaved changes")).not.toBeInTheDocument();
  });

  it("reports an address for a case that cannot exist", async () => {
    mockApi({ "/cases": () => json({ cases: [] }) });
    openAt("/cases/abc");
    expect(await screen.findByRole("alert")).toHaveTextContent("There is no such case.");
  });

  it("opens a company from its address and filters companies by name", async () => {
    const facts = { total_assets: 1, sales: 1, net_income: 1, cash: null, long_term_debt: null, common_equity: null };
    const company = (id: string, name: string) => ({ id, name, scores_current: true, years: [{ fiscal_year: 2001, status: "in_sample", note: "Fit.", facts, score: null }] });
    mockApi({
      "/profiles": () => json({ companies: [{ id: "a", name: "Alpha Inc." }, { id: "b", name: "Beta Corp." }] }),
      "/profiles/b": () => json(company("b", "Beta Corp.")),
      "/profiles/a": () => json(company("a", "Alpha Inc.")),
    });
    openAt("/companies/b");
    expect(await screen.findByTestId("profile")).toHaveTextContent("Beta Corp.");
    fireEvent.change(screen.getByLabelText("Search companies by name"), { target: { value: "alp" } });
    expect(screen.queryByRole("button", { name: "Beta Corp." })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Alpha Inc." }));
    expect(window.location.pathname).toBe("/companies/a");
  });

  it("opens the menu on small screens and closes it with Escape", () => {
    mockApi();
    openAt("/about");
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    const menu = screen.getByRole("dialog", { name: "Menu" });
    expect(within(menu).getByRole("link", { name: "Compare companies" })).toBeInTheDocument();
    fireEvent.keyDown(menu, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
