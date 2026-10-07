import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { DemosResponse, PredictResponse, SystemInfo } from "./lib/types";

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
  notes: ["Inference only: nothing you enter is stored."],
};

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

function mockApi(overrides: Record<string, () => Promise<Response>> = {}) {
  const fn = vi.fn((url: string) => {
    const path = url.replace("/api", "");
    if (overrides[path]) return overrides[path]();
    if (path === "/health") return json({ status: "ok", model_loaded: true });
    if (path === "/demos") return json(DEMOS);
    if (path === "/predict") return json(result(57.2));
    if (path === "/system") return json(SYSTEM);
    return json({}, 404);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

const predictCalls = (fn: ReturnType<typeof vi.fn>) => fn.mock.calls.filter((c) => String(c[0]).endsWith("/predict"));
const gallery = () => screen.findAllByRole("listitem");
const goto = (name: string) => fireEvent.click(screen.getAllByRole("button", { name: new RegExp(`^${name}`) })[0]);

describe("App", () => {
  beforeEach(() => vi.unstubAllGlobals());
  afterEach(() => vi.unstubAllGlobals());

  it("offers at least ten example companies, labelled fictional", async () => {
    mockApi();
    render(<App />);
    expect((await gallery()).length).toBeGreaterThanOrEqual(10);
    expect(screen.getByText(/fictional and synthetic/)).toBeInTheDocument();
  });

  it("clicking an example fills the form and runs the real prediction in one step", async () => {
    const fn = mockApi();
    render(<App />);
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
    render(<App />);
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
    render(<App />);
    await gallery();
    goto("Compare");
    fireEvent.click(screen.getByText(/Run comparison on all 12/));
    const table = await screen.findByTestId("compare");
    expect(predictCalls(fn)).toHaveLength(12);
    expect(within(table).getAllByRole("row")).toHaveLength(13);
  });

  it("validates before calling the API and highlights problems", async () => {
    const fn = mockApi();
    render(<App />);
    await gallery();
    fireEvent.change(screen.getByLabelText("Receivables (current year)"), { target: { value: "abc" } });
    fireEvent.click(screen.getByText("ANALYZE FRAUD RISK"));
    expect(await screen.findByText("Please provide MD&A text.")).toBeInTheDocument();
    expect(screen.getByText("Enter a number")).toBeInTheDocument();
    expect(screen.getByLabelText("Total assets (current year)")).toHaveAttribute("aria-invalid", "true");
    expect(predictCalls(fn)).toHaveLength(0);
  });

  it("shows a loading state and blocks duplicate submissions", async () => {
    let release: (r: Response) => void = () => {};
    const fn = mockApi({ "/predict": () => new Promise<Response>((res) => (release = res)) });
    render(<App />);
    fireEvent.click((await gallery())[0]);
    expect(await screen.findByText("Analyzing financial and textual information...")).toBeInTheDocument();
    const button = screen.getByText("ANALYZE FRAUD RISK");
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(predictCalls(fn)).toHaveLength(1);
    release(new Response(JSON.stringify(result(57.2)), { status: 200 }));
    expect(await screen.findByTestId("results")).toBeInTheDocument();
    expect(button).not.toBeDisabled();
  });

  it("explains an unreachable API", async () => {
    mockApi({ "/predict": () => Promise.reject(new TypeError("Failed to fetch")) });
    render(<App />);
    fireEvent.click((await gallery())[0]);
    expect(await screen.findByRole("alert")).toHaveTextContent("VERITAS API is unavailable. Start the application again with: python run_frontend.py");
    expect(screen.queryByTestId("results")).not.toBeInTheDocument();
  });

  it("shows a friendly model-loading message without server internals", async () => {
    mockApi({ "/predict": () => json({ detail: "model unavailable: FileNotFoundError: C:/secret/path.joblib" }, 503) });
    render(<App />);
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
    render(<App />);
    expect(await screen.findByText("Real public companies")).toBeInTheDocument();
    expect(screen.getByText("Real companies are historical public filings.")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Real Co Inc.").closest("button")!);
    await screen.findByTestId("results");
    expect(screen.getByTestId("risk-level")).toHaveTextContent(/high risk/i);
    expect(screen.getByTestId("fusion-score")).toBeInTheDocument();
    expect(screen.getByTestId("real-note")).toHaveTextContent("not as an accusation");
    expect(screen.getByTestId("fusion-percentile")).toHaveTextContent("99.6");
    goto("Compare");
    fireEvent.click(screen.getByText(/Run comparison on all 13/));
    const table = await screen.findByTestId("compare");
    expect(within(table).getAllByText("High").length).toBeGreaterThan(0);
  });

  it("System tab is transparent about the running models, pipeline and research results", async () => {
    mockApi();
    render(<App />);
    goto("System");
    const panel = await screen.findByTestId("system");
    expect(within(panel).getByText("Predictions served")).toBeInTheDocument();
    expect(within(panel).getByText("28,579 firm-years")).toBeInTheDocument();
    expect(within(panel).getByText("Validate input")).toBeInTheDocument();
    expect(within(panel).getByText(/0\.0188/)).toBeInTheDocument();
    expect(within(panel).getByText(/nothing you enter is stored/i)).toBeInTheDocument();
  });
});
