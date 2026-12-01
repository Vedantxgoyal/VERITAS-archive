import Card from "@/components/ui/Card";
import type { ModelResults } from "@/lib/types";
import { metricValue } from "./metrics";
import ScrollArea from "@/components/ui/ScrollArea";

const LIMITS = [
  "Discrimination is weak: on held-out years the models beat random ranking, but not by much, and most flagged filings are not known cases.",
  "Company size explains a large part of the financial signal.",
  "Adding text to the financial model changed little, was not stable in the later period, and the study is underpowered to settle it.",
  "Labels come from one source (SEC enforcement releases). Recent years are undercounted because enforcement lags by years.",
  "Filing dates are not in the text data, so what was public on a given date cannot be enforced.",
  "Scores are not calibrated probabilities.",
];

export default function Method({ data }: { data: ModelResults }) {
  const size = data.size_control;
  return (
    <>
      <Card testId="limitations" eyebrow="Read first" title="Limitations">
        <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-amber-100">
          {LIMITS.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      </Card>

      <Card eyebrow="Method" title="How the models were built" subtitle="Time-ordered splits; settings chosen on validation only; nothing learned from test rows; each model scored on the test set once. Fusion uses a text score produced without seeing the row's own firm.">
        <ScrollArea label="How the models were built">
          <table aria-label="How the models were built" className="w-full text-sm">
            <thead className="text-left text-xs text-slate-400">
              <tr>
                <th className="py-1 pr-3 font-medium">Model</th>
                <th className="py-1 pr-3 font-medium">Form</th>
                <th className="py-1 pr-3 font-medium">Chosen settings</th>
                <th className="py-1 pr-3 text-right font-medium">Fitted on</th>
                <th className="py-1 font-medium">Test scored</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/10">
              {data.chosen.map((c) => (
                <tr key={c.model}>
                  <td className="py-2 pr-3 font-semibold text-white">{c.model}</td>
                  <td className="py-2 pr-3 text-slate-300">{c.kind}</td>
                  <td className="py-2 pr-3 font-mono text-xs text-slate-300">
                    {Object.entries(c.settings)
                      .map(([k, v]) => `${k}=${v ?? "none"}`)
                      .join(", ")}
                  </td>
                  <td className="py-2 pr-3 text-right font-mono text-xs">
                    {c.fit_rows.toLocaleString("en-US")} rows, {c.fit_positives} cases
                  </td>
                  <td className="py-2 text-xs text-slate-400">{c.scored_at.slice(0, 10)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      </Card>

      {size ? (
        <Card testId="size-control" eyebrow="Size check, validation only" title="How much is just company size?" subtitle={size.caveat}>
          <table aria-label="Company size compared with the models" className="w-full text-sm">
            <thead className="text-xs text-slate-400">
              <tr>
                <th className="py-1 text-left font-medium">Model</th>
                <th className="py-1 text-right font-medium">PR-AUC</th>
                <th className="py-1 text-right font-medium">ROC-AUC</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/10">
              {size.models.map((m) => (
                <tr key={m.id}>
                  <td className="py-2 text-slate-200">{m.name}</td>
                  <td className="py-2 text-right font-mono">{metricValue("pr_auc", m.metrics.pr_auc)}</td>
                  <td className="py-2 text-right font-mono">{metricValue("roc_auc", m.metrics.roc_auc)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-slate-400">
            {size.rows.toLocaleString("en-US")} validation firm-years, {size.positives} known cases.
          </p>
        </Card>
      ) : (
        <Card title="Size check not available" />
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card eyebrow="Statistical power" title="What could the test set detect?">
          {data.power ? (
            <>
              <p className="mb-2 text-sm text-slate-300">
                With {data.power.positives} known cases across {data.power.firms.toLocaleString("en-US")} firms, the smallest PR-AUC gain detected 80% of the time, by how alike two models' scores are:
              </p>
              <ul className="space-y-1 font-mono text-xs text-slate-200">
                {data.power.minimum_detectable.map((d) => (
                  <li key={d.correlation}>
                    correlation {d.correlation}: about +{Math.round(d.relative_gain * 100)}% (PR-AUC {d.pr_auc.toFixed(4)})
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p className="text-sm text-slate-300">Not available.</p>
          )}
        </Card>
        <Card eyebrow="Language model" title="Not part of the models">
          <p className="text-sm text-slate-300">
            {data.llm
              ? `${data.llm.model.split(" (")[0]} needed about ${Math.round(data.llm.seconds_per_document)} seconds per excerpt on this computer's processor, too slow for ${data.llm.documents.toLocaleString("en-US")} filings, so it was not run.`
              : "No feasibility record was found."}
          </p>
        </Card>
      </div>
    </>
  );
}
