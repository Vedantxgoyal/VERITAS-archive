import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { CaseEvent, CaseEvidence, CompanyInvestigation, CompanyRow, PassageIndex, SavedCase } from "./lib/types";

const TEXT = "Opening words about the credit facility.";
const REQUEST = { financial_features: { at: 1 }, mda_text: TEXT };

const saved = (id: number, over: Partial<SavedCase> = {}): SavedCase => ({
  id, title: `Case title ${id}`, company: `Company ${id}`, status: "open", risk_level: "Low", fusion_percentile: 10,
  created_at: "2026-11-30T10:00:00+00:00", updated_at: "2026-11-30T10:00:00+00:00", notes: "", model_changed: false, request: REQUEST,
  snapshot: { risk_level: "Low", fusion_score: -5, fusion_percentile: 10, financial_percentile: 10, nlp_percentile: 10, warnings: [], model_version: "v", fiscal_year: 2014, real: true, matched_example: true },
  ...over,
});
const ROW: CompanyRow = { id: "alpha", name: "Alpha Inc.", real: true, fiscal_year: 2014, description: "", tags: [], cik: 1, total_assets: 1, risk_level: "Low", fusion_percentile: 10, financial_percentile: 10, nlp_percentile: 10, unscored_reason: null };

/** A small stand-in for the case endpoints, keeping state like the server does. */
function server(initial: SavedCase[] = [saved(1)]) {
  const cases = new Map(initial.map((c) => [c.id, c]));
  let evidence: CaseEvidence[] = [];
  let events: CaseEvent[] = [{ id: 1, kind: "created", detail: "Case created: Case title 1", at: "2026-11-30T10:00:00+00:00" }];
  let clock = 0;
  const calls: { method: string; path: string; body: unknown }[] = [];
  const touch = (id: number, detail: string) => {
    clock += 1;
    cases.set(id, { ...cases.get(id)!, updated_at: `2026-11-30T11:${String(clock).padStart(2, "0")}:00+00:00` });
    events = [...events, { id: events.length + 1, kind: "x", detail, at: "2026-11-30T11:00:00+00:00" }];
  };
  const json = (body: unknown, status = 200) => Promise.resolve(new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

  const fn = vi.fn((url: string, init?: RequestInit) => {
    const [path, query = ""] = url.replace("/api", "").split("?");
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(init.body as string) : undefined;
    calls.push({ method, path: path + (query ? `?${query}` : ""), body });
    const parts = path.split("/").filter(Boolean);
    if (path === "/health") return json({ status: "ok", model_loaded: true });
    if (path === "/demos") return json({ disclaimer: "d", companies: [] });
    if (path === "/companies") return json({ companies: [ROW, { ...ROW, id: "thin", name: "Thin Co", risk_level: null }] });
    if (path === "/companies/alpha/investigation") return json(DETAIL);
    if (path === "/passages") return json(INDEX);
    if (path === "/cases" && method === "POST") {
      const made = saved(cases.size + 1, { title: body.title ?? "Alpha Inc.", notes: body.notes ?? "" });
      cases.set(made.id, made);
      return json(made, 201);
    }
    if (path === "/cases") return json({ cases: [...cases.values()] });
    const found = cases.get(Number(parts[1]));
    if (parts[0] !== "cases" || !found) return json({ detail: "no such case" }, 404);
    if (parts[2] === "report") {
      events = [...events, { id: events.length + 1, kind: "report", detail: "Report generated", at: "2026-11-30T12:00:00+00:00" }];
      return Promise.resolve(new Response("<html>report</html>", { status: 200 }));
    }
    if (parts[2] === "events") return json({ events });
    if (parts[2] === "evidence" && method === "GET") return json({ evidence: evidence.filter((e) => e.case_id === found.id) });
    if (parts[2] === "evidence" && method === "POST") {
      if (evidence.some((e) => e.case_id === found.id && e.start === body.start)) return json({ detail: "this passage is already in the case" }, 409);
      const item = { id: evidence.length + 1, case_id: found.id, start: body.start, end: body.end, quote: TEXT.slice(body.start, body.end), text_sha256: body.text_sha256, note: body.note ?? "", created_at: "2026-11-30T11:00:00+00:00" };
      evidence = [...evidence, item];
      touch(found.id, "Evidence added");
      return json(item, 201);
    }
    if (parts[2] === "evidence" && method === "PATCH") {
      evidence = evidence.map((e) => (e.id === Number(parts[3]) ? { ...e, note: body.note } : e));
      touch(found.id, "Note edited");
      return json(evidence.find((e) => e.id === Number(parts[3])));
    }
    if (parts[2] === "evidence" && method === "DELETE") {
      evidence = evidence.filter((e) => e.id !== Number(parts[3]));
      touch(found.id, "Evidence removed");
      return json(null, 204);
    }
    if (method === "PATCH") {
      cases.set(found.id, { ...found, ...body });
      touch(found.id, "Case changed");
    }
    return json(cases.get(found.id));
  });
  vi.stubGlobal("fetch", fn);
  return {
    calls,
    seed: (item: Partial<CaseEvidence>) => {
      evidence = [...evidence, { id: evidence.length + 1, case_id: 1, start: 0, end: 7, quote: "Opening", text_sha256: "feed", note: "", created_at: "2026-11-30T10:30:00+00:00", ...item }];
    },
  };
}

const INDEX: PassageIndex = {
  text: TEXT,
  source: { company: "Alpha Inc.", description: "Real historical filing from the research dataset.", fiscal_year: 2014, filing: { cik: 1, filename: "a.htm", section: "Item 7" }, text_characters: TEXT.length, text_sha256: "feed" },
  passages: [{ index: 1, start: 0, end: TEXT.length, contribution: 0.1, contribution_with_generic_terms: 0.1, highlights: [], terms: [] }],
  terms: [], generic_rule: "", method: "Approximation.", units: "",
};
const DETAIL = {
  company: ROW, request: REQUEST,
  result: { financial_score: 0, nlp_score: 0, fusion_score: 0, financial_percentile: 10, nlp_percentile: 10, fusion_percentile: 10, score_type: "", risk_level: "Low", model_agreement: { label: "agree", percentile_gap: 0, note: "" }, top_financial_factors: [], top_text_signals: [], text_contribution_to_fusion: 0, trace: {}, timing_ms: 1, warnings: [], limitations: [], model_version: "v" },
  investigation: { source: INDEX.source, reasons: { groups: [], intercept: 0, fusion_score: 0, note: "" }, factors: [], passages: { passages_total: 1, raising: [], lowering: [], term_total: 0, generic_total: 0, generic_rule: "", method: "" }, peers: { available: false, reason: "x", fiscal_year: null, peers: 0, definition: "", features: [] } },
} as unknown as CompanyInvestigation;

const openAt = (path: string) => {
  window.history.pushState({}, "", path);
  return render(<App />);
};
const link = (name: string) => screen.getByRole("link", { name });

describe("investigations", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    window.localStorage.clear();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("filters and searches cases, keeping the status filter in the address", async () => {
    server([saved(1), saved(2, { status: "closed" })]);
    openAt("/cases?status=closed");
    expect(await screen.findByRole("button", { name: /Case title 2/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Case title 1/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Case title 2/ }));
    await screen.findByTestId("case-detail");
    expect(window.location.pathname + window.location.search).toBe("/cases/2?status=closed");
    fireEvent.change(screen.getByLabelText("Filter by status"), { target: { value: "all" } });
    fireEvent.change(screen.getByLabelText("Search cases"), { target: { value: "company 1" } });
    expect(screen.getByRole("button", { name: /Case title 1/ })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search cases"), { target: { value: "nothing" } });
    expect(screen.getByText("No case matches.")).toBeInTheDocument();
  });

  it("creates a case for a chosen company with a title and notes, offering only scored companies", async () => {
    const s = server([]);
    openAt("/cases");
    fireEvent.click(await screen.findByRole("button", { name: "New investigation" }));
    const company = await screen.findByLabelText("Company and filing");
    expect(within(company).queryByText(/Thin Co/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create case" })).toBeDisabled();
    fireEvent.change(company, { target: { value: "alpha" } });
    fireEvent.change(screen.getByLabelText(/^Title/), { target: { value: "  Receivables  " } });
    fireEvent.change(screen.getByLabelText("First notes"), { target: { value: "Why." } });
    fireEvent.click(screen.getByRole("button", { name: "Create case" }));
    await screen.findByTestId("case-detail");
    expect(window.location.pathname).toBe("/cases/1");
    expect(s.calls.find((c) => c.method === "POST" && c.path === "/cases")!.body).toEqual({ request: REQUEST, title: "Receivables", notes: "Why." });
  });

  it("shows quoted passages and the timeline, and saves, keeps and removes passage notes", async () => {
    const s = server();
    s.seed({});
    openAt("/cases/1");
    const item = await screen.findByTestId("case-evidence");
    expect(item).toHaveTextContent("Characters 0-7");
    expect(item.querySelector("blockquote")).toHaveTextContent("Opening");
    expect(await screen.findByTestId("case-timeline")).toHaveTextContent("Case created: Case title 1");
    const exportButton = screen.getByRole("button", { name: "Export report" });
    fireEvent.change(screen.getByLabelText("Note on characters 0-7"), { target: { value: "Check this." } });
    expect(exportButton).toBeDisabled();
    // the unsaved note survives leaving the page
    fireEvent.click(link("About VERITAS"));
    fireEvent.click(link("Investigations"));
    fireEvent.click(await screen.findByRole("button", { name: /Case title 1/ }));
    expect(await screen.findByLabelText("Note on characters 0-7")).toHaveValue("Check this.");
    fireEvent.click(screen.getByRole("button", { name: "Save note" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Export report" })).toBeEnabled());
    await waitFor(() => expect(screen.getByTestId("case-timeline")).toHaveTextContent("Note edited"));
    fireEvent.click(await screen.findByRole("button", { name: "Remove passage" }));
    expect(s.calls.some((c) => c.method === "DELETE")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Confirm removal" }));
    expect(await screen.findByText(/No passage yet/)).toBeInTheDocument();
  });

  it("downloads the report and adds it to the timeline", async () => {
    const s = server();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    openAt("/cases/1");
    fireEvent.click(await screen.findByRole("button", { name: "Export report" }));
    expect(await screen.findByText("Report downloaded")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("case-timeline")).toHaveTextContent("Report generated"));
    expect(click).toHaveBeenCalledTimes(1);
    expect((click.mock.contexts[0] as HTMLAnchorElement).download).toBe("veritas-report-1-company-1.html");
    expect(s.calls.find((c) => c.path === "/cases/1/report")!.method).toBe("POST");
    click.mockRestore();
  });

  it("keeps a closed case read only but still exportable", async () => {
    const s = server([saved(1, { status: "closed" })]);
    s.seed({ note: "Kept." });
    openAt("/cases/1");
    expect(await screen.findByLabelText("Note on characters 0-7")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Remove passage" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export report" })).toBeEnabled();
  });

  it("adds a passage from the explorer to a matching open case, and reports a duplicate", async () => {
    const s = server([saved(1), saved(2, { status: "closed" })]);
    openAt("/companies/alpha/evidence");
    fireEvent.click(await screen.findByRole("button", { name: "Details" }));
    const box = await screen.findByRole("group", { name: "Add to investigation" });
    const select = await within(box).findByLabelText("Case");
    expect(select).toHaveValue("1");
    expect(box).toHaveTextContent("1 closed case on this text");
    fireEvent.change(within(box).getByLabelText("Why this passage matters"), { target: { value: "Facility." } });
    fireEvent.click(within(box).getByRole("button", { name: "Add passage" }));
    expect(await screen.findByText("Passage added to case 1")).toBeInTheDocument();
    expect(s.calls.find((c) => c.path === "/cases?text_sha256=feed")).toBeDefined();
    expect(s.calls.find((c) => c.method === "POST" && c.path === "/cases/1/evidence")!.body).toEqual({ start: 0, end: TEXT.length, text_sha256: "feed", note: "Facility." });
    expect(within(box).getByRole("link", { name: "Open case 1" })).toHaveAttribute("href", "/cases/1");
    fireEvent.click(within(box).getByRole("button", { name: "Add passage" }));
    expect(await within(box).findByRole("alert")).toHaveTextContent("already in the case");
  });

  it("starts a new case from a passage when none matches", async () => {
    const s = server([]);
    openAt("/companies/alpha/evidence");
    fireEvent.click(await screen.findByRole("button", { name: "Details" }));
    const box = await screen.findByRole("group", { name: "Add to investigation" });
    expect(await within(box).findByLabelText("Case")).toHaveValue("new");
    fireEvent.click(within(box).getByRole("button", { name: "Add passage" }));
    expect(await screen.findByText("Passage added to case 1")).toBeInTheDocument();
    const posts = s.calls.filter((c) => c.method === "POST" && c.path.startsWith("/cases")).map((c) => c.path);
    expect(posts).toEqual(["/cases", "/cases/1/evidence"]);
    await waitFor(() => expect(within(box).getByLabelText("Case")).toHaveValue("1"));
  });
});
