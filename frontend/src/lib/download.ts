import { fetchCaseFile } from "@/api/client";
import type { PredictRequest } from "./types";

/** Downloads the printable case file for exactly this request. */
export async function downloadCaseFile(request: PredictRequest, name?: string): Promise<void> {
  const url = URL.createObjectURL(new Blob([await fetchCaseFile(request)], { type: "text/html" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `veritas-case-${(name ?? "company").toLowerCase().replace(/[^a-z0-9]+/g, "-")}.html`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
