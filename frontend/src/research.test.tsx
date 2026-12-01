import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { metricValue, randomValue } from "./features/research/metrics";
import type { DatasetFacts, ModelEntry, ModelResults, SplitResult, SystemInfo } from "./lib/types";

const entry = (id: string, name: string, pr: number, withIntervals = true): ModelEntry => ({
  id, name,
  metrics: { pr_auc: pr, roc_auc: 0.66, precision_at_1pct: 0.01, recall_at_1pct: 0.02, lift_at_1pct: 1.5, precision_at_5pct: 0.026, recall_at_5pct: 0.145, lift_at_5pct: 2.89, precision_at_10pct: 0.022, recall_at_10pct: 0.24, lift_at_10pct: 2.4 },
  intervals: withIntervals ? { pr_auc: [pr - 0.001, pr + 0.001] } : {},
});
const split = (name: SplitResult["split"], pr: number, positives: number): SplitResult => ({
  split: name, role: `role of ${name}`, rows: 1000, positives, prevalence: positives / 1000,
  models: [entry("fusion", "Financial + text", pr), entry("b0_altman_z", "Altman Z (benchmark)", 0.0066, false)],
  comparisons: [{ metric: "pr_auc", model: "Financial + text", baseline: "Financial", delta: 0.0014, ci95: name === "late" ? [-0.002, 0.001] : [0.00001, 0.007] }],
});
const training = { metrics: null, note: "Training-set performance was not saved, so none is shown.", fit_sets: { tuning: { rows: 22364, positives: 153 }, final: { rows: 28579, positives: 209 } } };
const MODELS: ModelResults = {
  populations: [
    { id: "text", name: "With text", training, splits: [split("validation", 0.05, 119), split("test", 0.0188, 145), split("late", 0.0113, 53)] },
    { id: "financial", name: "All rows", training, splits: [split("test", 0.0137, 192)] },
  ],
  chosen: [{ model: "Financial", kind: "logistic regression", settings: { C: 0.1, class_weight: null }, fit_rows: 28579, fit_positives: 209, scored_at: "2026-10-06T12:00:00" }],
  compared: [
    {
      title: "Financial model", rows: 6278, positives: 119, rule: "Switch only if the interval is above zero.",
      options: [{ name: "LightGBM (boosted trees)", pr_auc: 0.0562, chosen: false }, { name: "Logistic regression", pr_auc: 0.0487, chosen: true }],
      difference: { label: "LightGBM minus logistic regression", delta: 0.0075, ci95: [-0.0218, 0.0483] },
    },
  ],
  size_control: { split: "validation", caveat: "Size caveat.", rows: 6278, positives: 119, models: [entry("size_only", "Company size only", 0.0369)] },
  power: { positives: 145, firms: 5095, minimum_detectable: [{ correlation: 0.6, pr_auc: 0.0283, relative_gain: 0.626 }] },
  llm: { model: "llama3.2:3b (Ollama)", seconds_per_document: 235, documents: 64749 },
  unavailable: [],
};

const DATASET: DatasetFacts = {
  version: { name: "dataset_v1", created_at: "2026-10-06T11:00:00", sources: { text: "edgar corpus" }, attrition: [{ step: "All rows in the financial data", rows: 146045, positives: 964 }, { step: "Usable MD&A text", rows: 64749, positives: 599 }], positives_by_year: [{ fiscal_year: 1994, positives: 2 }] },
  splits: { name: "splits_v1", created_at: "2026-10-06T12:00:00", periods: { test: [2004, 2008] }, excluded: "x", purge: "y", counts: { text: { test: { rows: 15901, positives: 145, purged_positives: 0 } }, financial: { test: { rows: 29185, positives: 192 } } }, protocol: { file: "P.md", version: "1.0", sha256: "ab" }, file_sha256: "cd" },
  leakage_tests: { summary: { passed: 1, failed: 0, skipped: 1 }, tests: [{ name: "test_no_future", outcome: "passed", reason: null }, { name: "test_L12_text", outcome: "skipped", reason: "not testable yet" }] },
  issues: [{ recorded: "when built", items: ["One label source."] }],
  v2: { status: "stopped", gate: [{ set: "test", events: 96, minimum: 200, met: false }] },
  unavailable: [],
};

const SYSTEM: SystemInfo = {
  api: { status: "ok", python: "3.12", uptime_s: 10, requests_served: 0, last_predict_ms: null, model_load_s: 1, error: null },
  model: null, pipeline: [], research: null, notes: ["A note."],
  components: [
    { name: "Prediction API", status: "ok", detail: "Answering." },
    { name: "Peer table", status: "unavailable", detail: "Not built." },
    { name: "Login and PostgreSQL service", status: "not_connected", detail: "Separate." },
    { name: "Language model", status: "not_implemented", detail: "None." },
  ],
  requests: { overall: { count: 3, median_ms: 12, p95_ms: 40, max_ms: 41 }, routes: [{ route: "/companies", count: 3, median_ms: 12, p95_ms: 40, max_ms: 41 }], refused: 1, server_errors: [{ at: "2026-12-01T10:00:00+00:00", method: "GET", route: "/dataset", status: 500 }] },
  checked_at: "2026-12-01T10:00:00+00:00",
};

const json = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
function mockApi(overrides: Record<string, () => Promise<Response>> = {}) {
  const routes: Record<string, () => Promise<Response>> = {
    "/health": () => json({ status: "ok", model_loaded: true }),
    "/demos": () => json({ disclaimer: "d", companies: [] }),
    "/models": () => json(MODELS),
    "/dataset": () => json(DATASET),
    "/system": () => json(SYSTEM),
    ...overrides,
  };
  const fn = vi.fn((url: string) => (routes[url.replace("/api", "")] ?? (() => json({}, 404)))());
  vi.stubGlobal("fetch", fn);
  return fn;
}
const openAt = (path: string) => {
  window.history.pushState({}, "", path);
  return render(<App />);
};

describe("research and status pages", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("formats metrics and knows what a random ranking scores", () => {
    expect([metricValue("pr_auc", 0.018806), metricValue("roc_auc", 0.6638), metricValue("lift_at_5pct", 2.893), metricValue("recall_at_5pct", 0.1448), metricValue("pr_auc", null)]).toEqual(["0.0188", "0.664", "2.89×", "14.5%", "not saved"]);
    expect([randomValue("pr_auc", 0.009), randomValue("roc_auc", 0.009), randomValue("lift_at_5pct", 0.009), randomValue("recall_at_10pct", 0.009)]).toEqual([0.009, 0.5, 1, 0.1]);
  });

  it("shows one split at a time, opening on test, and never mixes figures", async () => {
    mockApi();
    openAt("/models");
    const results = await screen.findByTestId("split-results");
    expect(results).toHaveTextContent("1,000 firm-years, 145 known cases");
    expect(within(results).getByTestId("model-fusion")).toHaveTextContent("0.01880.0178 to 0.0198");
    expect(document.body).not.toHaveTextContent("0.0500");
    expect(document.body).not.toHaveTextContent("0.0113");
    expect(screen.getByTestId("comparisons")).toHaveTextContent("+0.0014 [0.00001, 0.0070] excludes zero");
    fireEvent.click(screen.getByRole("tab", { name: "Late period" }));
    expect(window.location.search).toContain("split=late");
    expect(screen.getByTestId("model-fusion")).toHaveTextContent("0.0113");
    expect(screen.getByTestId("split-results")).not.toHaveTextContent("0.0188");
    expect(screen.getByTestId("comparisons")).toHaveTextContent("includes zero");
    fireEvent.click(screen.getByRole("tab", { name: "Validation" }));
    expect(screen.getByTestId("split-results")).toHaveTextContent("role of validation");
  });

  it("reports no training performance, and says when a split has no results", async () => {
    mockApi();
    openAt("/models?split=training");
    const training = await screen.findByTestId("training");
    expect(training).toHaveTextContent("Performance not reported");
    expect(training).toHaveTextContent("28,579 firm-years, 209 known cases");
    expect(screen.queryByTestId("split-results")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Which firm-years"), { target: { value: "financial" } });
    fireEvent.click(screen.getByRole("tab", { name: "Late period" }));
    expect(screen.getByText("Not available")).toBeInTheDocument();
  });

  it("changes the alert budget and the charted metric", async () => {
    mockApi();
    openAt("/models");
    await screen.findByTestId("split-results");
    fireEvent.click(screen.getByRole("button", { name: "Lift at top 5%" }));
    expect(screen.getByRole("list", { name: "Lift at top 5% by model" })).toHaveTextContent("a random ranking (1.00×)");
    fireEvent.change(screen.getByLabelText("Share of filings flagged"), { target: { value: "10" } });
    expect(screen.getByRole("list", { name: "Lift at top 10% by model" })).toHaveTextContent("2.40×");
  });

  it("shows the method, size check, power and limitations", async () => {
    mockApi();
    openAt("/models?tab=method");
    expect(await screen.findByTestId("limitations")).toHaveTextContent("Discrimination is weak");
    expect(screen.getByTestId("size-control")).toHaveTextContent("Size check, validation only");
    expect(screen.getByText(/about \+63%/)).toBeInTheDocument();
    expect(screen.getByText(/235 seconds per excerpt/)).toBeInTheDocument();
  });

  it("shows what was compared on validation, including a higher score that was not chosen", async () => {
    mockApi();
    openAt("/models?tab=compared");
    const group = await screen.findByTestId("compared-Financial model");
    const rows = within(group).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("LightGBM (boosted trees)0.0562Not chosen");
    expect(rows[1]).toHaveTextContent("Logistic regression0.0487Chosen");
    expect(group).toHaveTextContent("+0.0075 [-0.0218, 0.0483]");
    expect(group).toHaveTextContent("The interval includes zero");
    expect(screen.getByRole("note")).toHaveTextContent("Validation results only");
    expect(screen.queryByTestId("split-results")).not.toBeInTheDocument();
  });

  it("names missing result files", async () => {
    mockApi({ "/models": () => json({ ...MODELS, size_control: null, unavailable: ["size_control_text_validation.json"] }) });
    openAt("/models?tab=method");
    expect(await screen.findByRole("note")).toHaveTextContent("size_control_text_validation.json");
    expect(screen.getByText("Size check not available")).toBeInTheDocument();
  });

  it("shows the dataset, splits, skipped checks and the stopped second version", async () => {
    mockApi();
    openAt("/models/data");
    expect(await screen.findByTestId("attrition")).toHaveTextContent("64,749 rows, 599 known cases");
    expect(screen.getByTestId("split-test")).toHaveTextContent("2004-200815,901145");
    fireEvent.change(screen.getByLabelText("Which firm-years"), { target: { value: "financial" } });
    expect(screen.getByTestId("split-test")).toHaveTextContent("29,185");
    const checks = screen.getByTestId("leakage");
    expect(checks).toHaveTextContent("1 passed, 0 failed, 1 skipped");
    expect(checks).toHaveTextContent("not testable yet");
    expect(checks).not.toHaveTextContent("no future");
    fireEvent.click(within(checks).getByRole("button", { name: "Show all 2 checks" }));
    expect(checks).toHaveTextContent("no future");
    expect(screen.getByTestId("dataset-v2")).toHaveTextContent("Stopped: too few cases");
    expect(document.title).toBe("Dataset and evaluation · VERITAS");
    const current = screen.getAllByRole("link", { current: "page" }).map((l) => l.getAttribute("href"));
    expect(current).toEqual(["/models/data"]);
  });

  it("shows each part in its real state, timings and errors", async () => {
    mockApi();
    openAt("/system");
    const parts = await screen.findByTestId("components");
    expect(parts).toHaveTextContent("1 part is unavailable");
    expect(within(parts).getByText("Peer table").parentElement).toHaveTextContent("Unavailable");
    expect(within(parts).getByText("Login and PostgreSQL service").parentElement).toHaveTextContent("Not connected");
    expect(within(parts).getByText("Language model").parentElement).toHaveTextContent("Not implemented");
    expect(screen.getByTestId("latency")).toHaveTextContent("/companies");
    expect(screen.getByTestId("errors")).toHaveTextContent("GET /dataset returned 500");
    expect(screen.getByTestId("errors")).toHaveTextContent("1 recent request was refused");
  });

  it("stops presenting the status as live when a later check fails", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let calls = 0;
    mockApi({ "/system": () => (++calls === 1 ? json(SYSTEM) : Promise.reject(new TypeError("down"))) });
    openAt("/system");
    await screen.findByTestId("components");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(4100));
    expect(await screen.findByRole("alert")).toHaveTextContent("The latest check failed. Showing what was true at 2026-12-01 10:00 UTC.");
    expect(screen.getByText("Not answering")).toBeInTheDocument();
  });
});
