import type {
  AskEvaluation, AskResult, CaseEvent, CaseEvidence, CaseStatus, CaseSummary, CompanyInvestigation, CompanyProfile, CompanyRow, Comparison, DatasetFacts, ModelResults, Overview, PassageIndex, DemosResponse, Evidence, InvestigateResponse, PredictRequest, PredictResponse, SavedCase, SystemInfo,
} from "@/lib/types";
import { PUBLIC_DEMO } from "@/lib/publicDemo";

const BASE = "/api";

export const UNAVAILABLE_MESSAGE = PUBLIC_DEMO
  ? "VERITAS is not answering. The site may be waking up; wait a minute and try again."
  : "VERITAS API is unavailable. Start the application again with: python run_frontend.py";

export class ApiError extends Error {
  constructor(
    message: string,
    public kind: "unavailable" | "model" | "input" | "server",
  ) {
    super(message);
  }
}

function describeValidation(detail: unknown): string {
  if (!Array.isArray(detail)) return "The request was rejected as invalid.";
  return detail
    .map((d: { loc?: string[]; msg?: string }) => `${(d.loc ?? []).slice(1).join(" > ")}: ${d.msg ?? "invalid"}`)
    .join("; ");
}

export const messageOf = (e: unknown) => (e instanceof ApiError ? e.message : UNAVAILABLE_MESSAGE);

async function call<T>(path: string, init?: RequestInit, read: (r: Response) => Promise<T> = (r) => r.json() as Promise<T>): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { headers: { "Content-Type": "application/json" }, ...init });
  } catch {
    throw new ApiError(UNAVAILABLE_MESSAGE, "unavailable");
  }
  if (res.ok) return await read(res);
  let body: { detail?: unknown } = {};
  try {
    body = await res.json();
  } catch {
    /* no JSON body */
  }
  // "not found" and "conflict" messages are written by the API for the user
  if ((res.status === 404 || res.status === 409) && typeof body.detail === "string") throw new ApiError(body.detail, "input");
  if (res.status === 422) throw new ApiError(describeValidation(body.detail), "input");
  if (res.status === 503) throw new ApiError(PUBLIC_DEMO ? UNAVAILABLE_MESSAGE : "The prediction model could not be loaded. Restart the application with: python run_frontend.py", "model");
  if (res.status === 502 || res.status === 504) throw new ApiError(UNAVAILABLE_MESSAGE, "unavailable");
  throw new ApiError("The server could not complete the analysis. Please try again.", "server");
}

export const predict = (req: PredictRequest) => call<PredictResponse>("/predict", { method: "POST", body: JSON.stringify(req) });
export const investigate = (req: PredictRequest) => call<InvestigateResponse>("/investigate", { method: "POST", body: JSON.stringify(req) });
export const fetchPassages = (req: PredictRequest) => call<PassageIndex>("/passages", { method: "POST", body: JSON.stringify(req) });
export const fetchCaseFile = (req: PredictRequest) => call<string>("/casefile", { method: "POST", body: JSON.stringify(req) }, (r) => r.text());
export const fetchOverview = () => call<Overview>("/overview");
export const fetchCompanies = () => call<{ companies: CompanyRow[] }>("/companies");
export const fetchComparison = (ids: string[]) => call<Comparison>(`/compare?ids=${ids.map(encodeURIComponent).join(",")}`);
export const fetchCompany = (id: string) => call<CompanyInvestigation>(`/companies/${encodeURIComponent(id)}/investigation`);
export const fetchProfile = (id: string) => call<CompanyProfile>(`/profiles/${encodeURIComponent(id)}`);
export const fetchCases = () => call<{ cases: CaseSummary[] }>("/cases");
export const fetchCase = (id: number) => call<SavedCase>(`/cases/${id}`);
export const saveCase = (request: PredictRequest, title?: string, notes?: string) =>
  call<SavedCase>("/cases", { method: "POST", body: JSON.stringify({ request, title: title || undefined, notes: notes || undefined }) });
export const fetchCasesFor = (textSha: string) => call<{ cases: CaseSummary[] }>(`/cases?text_sha256=${encodeURIComponent(textSha)}`);
export const fetchCaseEvidence = (id: number) => call<{ evidence: CaseEvidence[] }>(`/cases/${id}/evidence`);
export const addEvidence = (id: number, item: { start: number; end: number; text_sha256: string; note?: string }) =>
  call<CaseEvidence>(`/cases/${id}/evidence`, { method: "POST", body: JSON.stringify(item) });
export const updateEvidence = (id: number, evidenceId: number, note: string) =>
  call<CaseEvidence>(`/cases/${id}/evidence/${evidenceId}`, { method: "PATCH", body: JSON.stringify({ note }) });
export const removeEvidence = (id: number, evidenceId: number) =>
  call<null>(`/cases/${id}/evidence/${evidenceId}`, { method: "DELETE" }, () => Promise.resolve(null));
export const fetchCaseEvents = (id: number) => call<{ events: CaseEvent[] }>(`/cases/${id}/events`);
export const fetchCaseReport = (id: number) => call<string>(`/cases/${id}/report`, { method: "POST", body: "{}" }, (r) => r.text());
export const updateCase = (id: number, change: { title?: string; notes?: string; status?: CaseStatus }) =>
  call<SavedCase>(`/cases/${id}`, { method: "PATCH", body: JSON.stringify(change) });
export const deleteCase = (id: number) => call<null>(`/cases/${id}`, { method: "DELETE" }, () => Promise.resolve(null));
export const fetchDemos = () => call<DemosResponse>("/demos");
export const fetchSystem = () => call<SystemInfo>("/system");
export const askFiling = (request: PredictRequest, question: string) => call<AskResult>("/ask", { method: "POST", body: JSON.stringify({ request, question }) });
export const fetchAskEvaluation = () => call<AskEvaluation>("/ask/evaluation");
export const fetchModels = () => call<ModelResults>("/models");
export const fetchDataset = () => call<DatasetFacts>("/dataset");
export const fetchEvidence = () => call<Evidence>("/evidence");
export const fetchHealth = () => call<{ status: string; model_loaded: boolean; model_version?: string }>("/health");
