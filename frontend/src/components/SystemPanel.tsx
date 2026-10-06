import { useEffect, useState } from "react";
import { fetchSystem } from "@/api/client";
import type { SystemInfo } from "@/lib/types";
import { Card } from "./ResultsDashboard";

const uptime = (s: number) => (s < 90 ? `${s}s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`);

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl bg-slate-800/60 p-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{label}</p>
      <p className="mt-1 text-xl font-semibold text-slate-100">{value}</p>
      {sub && <p className="text-xs text-slate-400">{sub}</p>}
    </div>
  );
}

export default function SystemPanel() {
  const [info, setInfo] = useState<SystemInfo | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () =>
      fetchSystem()
        .then((s) => alive && (setInfo(s), setError(null)))
        .catch((e: Error) => alive && setError(e.message));
    load();
    const id = setInterval(load, 4000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  if (error && !info) return <div role="alert" className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">{error}</div>;
  if (!info) return <p className="text-sm text-slate-400">Loading system information...</p>;
  const m = info.model;
  return (
    <div className="space-y-5" data-testid="system">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="API" value={info.api.status === "ok" ? "Running" : "Model unavailable"} sub={`Python ${info.api.python}, up ${uptime(info.api.uptime_s)}`} />
        <Stat label="Predictions served" value={String(info.api.requests_served)} sub={info.api.last_predict_ms === null ? "none yet" : `last one took ${info.api.last_predict_ms.toFixed(0)} ms`} />
        <Stat label="Model" value={m ? m.version : "-"} sub={m && info.api.model_load_s !== null ? `loaded in ${info.api.model_load_s}s` : undefined} />
        <Stat label="Trained on" value={m?.fit_set ? `${m.fit_set.rows.toLocaleString("en-US")} firm-years` : "-"} sub={m?.fit_set ? `${m.fit_set.positives} labelled positives (FY1994-2003)` : undefined} />
      </div>

      <Card title="What happens when you click Analyze" subtitle="The real pipeline, in order. Nothing is trained, cached or stored per request.">
        <ol className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {info.pipeline.map((p, i) => (
            <li key={p.step} className="rounded-xl border border-slate-800 p-4">
              <p className="text-sm font-semibold text-slate-100">
                <span className="mr-2 inline-flex h-6 w-6 items-center justify-center rounded-full bg-indigo-600 text-xs text-white">{i + 1}</span>
                {p.step}
              </p>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{p.detail}</p>
            </li>
          ))}
        </ol>
      </Card>

      {m && (
        <Card title="Model artifact" subtitle="The persisted, already-fitted models the API loaded at startup">
          <dl className="grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2">
            {[
              ["Version", m.version],
              ["Created", m.created_at ?? "-"],
              ["Fit set", m.fit_set ? `${m.fit_set.stage} stage: purged train + validation, ${m.fit_set.rows.toLocaleString("en-US")} rows` : "-"],
              ["Fusion form", m.fusion_form],
              ["Financial features", `${m.financial_features} (${m.model_inputs} model inputs incl. missing-value flags)`],
              ["Text vocabulary", `${m.vocabulary_terms.toLocaleString("en-US")} terms`],
              ["Artifact", `${m.artifact_bytes ? (m.artifact_bytes / 1e6).toFixed(1) + " MB" : "-"}, sha256 ${m.artifact_sha256}...`],
              ["Matches research pipeline", m.equivalence_check_max_abs_diff === null ? "-" : `yes, max difference ${m.equivalence_check_max_abs_diff.toExponential(1)} on fit rows`],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 border-b border-slate-800 py-1.5">
                <dt className="text-slate-400">{k}</dt>
                <dd className="text-right font-medium text-slate-200">{v}</dd>
              </div>
            ))}
          </dl>
        </Card>
      )}

      {info.research && (
        <Card title="Research results behind these models" subtitle="Saved held-out results (FY2004-2008 test, FY2009-2011 late). PR-AUC is the primary metric; the base rate is 0.9%.">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
                  <th className="py-2 font-medium">Period</th>
                  <th className="px-3 py-2 text-right font-medium">Financial</th>
                  <th className="px-3 py-2 text-right font-medium">NLP</th>
                  <th className="px-3 py-2 text-right font-medium">Fusion</th>
                  <th className="px-3 py-2 text-right font-medium">Fusion minus Financial (95% CI)</th>
                </tr>
              </thead>
              <tbody>
                {(["test", "late"] as const).map((k) => {
                  const r = info.research![k];
                  return (
                    <tr key={k} className="border-b border-slate-800">
                      <td className="py-2 font-medium">{k === "test" ? "Test 2004-2008" : "Late 2009-2011"}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{r.pr_auc.baseline1.toFixed(4)}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{r.pr_auc.baseline2_nlp.toFixed(4)}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{r.pr_auc.fusion.toFixed(4)}</td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {r.fusion_minus_financial.delta >= 0 ? "+" : ""}
                        {r.fusion_minus_financial.delta.toFixed(4)} [{r.fusion_minus_financial.ci95[0].toFixed(4)}, {r.fusion_minus_financial.ci95[1].toFixed(4)}]
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-xs leading-relaxed text-slate-400">
            Discrimination is weak, firm size explains much of it, and fusion's small gain on the test period vanishes in the later period. With 145 test
            positives the study can only reliably detect improvements of roughly +60%, so a modest effect would go unnoticed either way.
          </p>
        </Card>
      )}

      <Card title="Honest notes">
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-300">
          {info.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
