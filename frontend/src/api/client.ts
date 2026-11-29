import type { DemosResponse, Evidence, InvestigateResponse, PredictRequest, PredictResponse, SystemInfo } from "@/lib/types";

const BASE = "/api";

export const UNAVAILABLE_MESSAGE = "VERITAS API is unavailable. Start the application again with: python run_frontend.py";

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
  if (res.status === 422) throw new ApiError(describeValidation(body.detail), "input");
  if (res.status === 503) throw new ApiError("The prediction model could not be loaded. Restart the application with: python run_frontend.py", "model");
  if (res.status === 502 || res.status === 504) throw new ApiError(UNAVAILABLE_MESSAGE, "unavailable");
  throw new ApiError("The server could not complete the analysis. Please try again.", "server");
}

export const predict = (req: PredictRequest) => call<PredictResponse>("/predict", { method: "POST", body: JSON.stringify(req) });
export const investigate = (req: PredictRequest) => call<InvestigateResponse>("/investigate", { method: "POST", body: JSON.stringify(req) });
export const fetchCaseFile = (req: PredictRequest) => call<string>("/casefile", { method: "POST", body: JSON.stringify(req) }, (r) => r.text());
export const fetchDemos = () => call<DemosResponse>("/demos");
export const fetchSystem = () => call<SystemInfo>("/system");
export const fetchEvidence = () => call<Evidence>("/evidence");
export const fetchHealth = () => call<{ status: string; model_loaded: boolean; model_version?: string }>("/health");
