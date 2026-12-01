/** The metrics shown, how to write them, and what a random ranking would score. */
export const CUTS = [1, 5, 10] as const;

export const metricLabel = (key: string) => {
  if (key === "pr_auc") return "PR-AUC";
  if (key === "roc_auc") return "ROC-AUC";
  const [kind, cut] = key.split("_at_");
  return `${kind[0].toUpperCase()}${kind.slice(1)} at top ${cut.replace("pct", "%")}`;
};

export function metricValue(key: string, v: number | null | undefined): string {
  if (v === null || v === undefined) return "not saved";
  if (key === "pr_auc") return v.toFixed(4);
  if (key === "roc_auc") return v.toFixed(3);
  if (key.startsWith("lift")) return `${v.toFixed(2)}×`;
  return `${(v * 100).toFixed(1)}%`;
}

export function randomValue(key: string, prevalence: number): number {
  if (key === "roc_auc") return 0.5;
  if (key.startsWith("lift")) return 1;
  if (key.startsWith("recall")) return Number(key.split("_at_")[1].replace("pct", "")) / 100;
  return prevalence; // precision and PR-AUC
}
