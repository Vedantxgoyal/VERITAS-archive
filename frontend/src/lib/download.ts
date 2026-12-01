import { fetchCaseFile, fetchCaseReport } from "@/api/client";
import type { PredictRequest } from "./types";

const slug = (name: string) => name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "case";

function saveHtml(html: string, filename: string): void {
  const url = URL.createObjectURL(new Blob([html], { type: "text/html" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Downloads the printable case file for exactly this request. */
export async function downloadCaseFile(request: PredictRequest, name?: string): Promise<void> {
  saveHtml(await fetchCaseFile(request), `veritas-case-${slug(name ?? "company")}.html`);
}

/** Downloads the investigation report of a saved case. */
export async function downloadCaseReport(id: number, company: string): Promise<void> {
  saveHtml(await fetchCaseReport(id), `veritas-report-${id}-${slug(company)}.html`);
}
