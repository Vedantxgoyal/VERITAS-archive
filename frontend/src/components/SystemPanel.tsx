import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { fetchSystem, messageOf } from "@/api/client";
import { when } from "@/lib/format";
import type { SystemInfo } from "@/lib/types";
import { buttonClass } from "./ui/button";
import Card from "./ui/Card";
import { ErrorState, LoadingState } from "./ui/States";
import ScrollArea from "@/components/ui/ScrollArea";

const REFRESH_MS = 4000;
const uptime = (s: number) => (s < 90 ? `${s}s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`);
const STATE = {
  ok: { label: "Working", dot: "bg-emerald-400", text: "text-emerald-300" },
  unavailable: { label: "Unavailable", dot: "bg-red-400", text: "text-red-300" },
  not_connected: { label: "Not connected", dot: "bg-slate-500", text: "text-slate-300" },
  not_implemented: { label: "Not implemented", dot: "bg-slate-500", text: "text-slate-300" },
};

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="glass-tile p-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{label}</p>
      <p className="mt-1 text-xl font-semibold text-slate-100">{value}</p>
      {sub && <p className="text-xs text-slate-400">{sub}</p>}
    </div>
  );
}

export default function SystemPanel() {
  const [info, setInfo] = useState<SystemInfo | null>(null);
  const [roundTrip, setRoundTrip] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let alive = true;
    const load = () => {
      const started = performance.now();
      return fetchSystem()
        .then((s) => {
          if (!alive) return;
          setRoundTrip(Math.round(performance.now() - started));
          setInfo(s);
          setError(null);
        })
        .catch((e) => alive && setError(messageOf(e)));
    };
    void load();
    const id = setInterval(load, REFRESH_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [attempt]);

  if (error && !info) return <ErrorState message={error} onRetry={() => setAttempt((n) => n + 1)} />;
  if (!info) return <LoadingState message="Loading system information..." />;
  const m = info.model;
  const timings = info.requests;
  const broken = info.components.filter((c) => c.status === "unavailable").length;
  return (
    <div className="space-y-5" data-testid="system">
      {error && (
        // what is on screen is old: say so instead of leaving it looking live
        <ErrorState message={`The latest check failed. Showing what was true at ${when(info.checked_at)}. ${error}`} onRetry={() => setAttempt((n) => n + 1)} />
      )}
      <div className={`grid gap-3 sm:grid-cols-2 lg:grid-cols-4 ${error ? "opacity-60" : ""}`}>
        <Stat label="API" value={error ? "Not answering" : info.api.status === "ok" ? "Running" : "Model unavailable"} sub={`Python ${info.api.python}, up ${uptime(info.api.uptime_s)}`} />
        <Stat label="Predictions served" value={String(info.api.requests_served)} sub={info.api.last_predict_ms === null ? "none yet" : `last one took ${info.api.last_predict_ms.toFixed(0)} ms`} />
        <Stat label="Model" value={m ? m.version : "-"} sub={m && info.api.model_load_s !== null ? `loaded in ${info.api.model_load_s}s` : undefined} />
        <Stat label="Trained on" value={m?.fit_set ? `${m.fit_set.rows.toLocaleString("en-US")} firm-years` : "-"} sub={m?.fit_set ? `${m.fit_set.positives} labelled positives (FY1994-2003)` : undefined} />
      </div>

      <Card testId="components" eyebrow="Parts" title={broken === 0 ? "Everything this app uses is available" : `${broken} part${broken === 1 ? " is" : "s are"} unavailable`} subtitle={`Checked ${when(info.checked_at)}. Gray parts are not part of this app.`}>
        <ul className="divide-y divide-white/10">
          {info.components.map((c) => (
            <li key={c.name} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
              <span className={`h-2.5 w-2.5 rounded-full ${STATE[c.status].dot}`} aria-hidden />
              <span className="min-w-56 text-sm font-semibold text-white">{c.name}</span>
              <span className={`w-32 text-xs font-semibold ${STATE[c.status].text}`}>{STATE[c.status].label}</span>
              <span className="flex-1 text-xs text-slate-400">{c.detail}</span>
            </li>
          ))}
        </ul>
        {info.api.error && <p className="mt-3 text-sm text-red-300">Model error: {info.api.error}</p>}
      </Card>

      <Card testId="latency" eyebrow="Speed" title="Response times" subtitle="Measured by the API over its most recent requests since it started, excluding the status checks themselves.">
        <p className="mb-3 text-sm text-slate-300">
          This browser's last status check took <strong className="text-white">{roundTrip} ms</strong> there and back.
        </p>
        {timings.overall === null ? (
          <p className="text-sm text-slate-400">No other request has been served yet.</p>
        ) : (
          <ScrollArea label="Request timings">
            <table aria-label="Request timings" className="w-full text-sm">
              <thead className="text-xs text-slate-400">
                <tr>
                  <th className="py-1 text-left font-medium">Request</th>
                  <th className="py-1 text-right font-medium">Count</th>
                  <th className="py-1 text-right font-medium">Median ms</th>
                  <th className="py-1 text-right font-medium">95th percentile ms</th>
                  <th className="py-1 text-right font-medium">Slowest ms</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/10">
                {[...timings.routes, { route: "All requests", ...timings.overall }].map((r) => (
                  <tr key={r.route}>
                    <td className="py-1.5 font-mono text-xs text-slate-200">{r.route}</td>
                    <td className="py-1.5 text-right font-mono">{r.count}</td>
                    <td className="py-1.5 text-right font-mono">{r.median_ms}</td>
                    <td className="py-1.5 text-right font-mono">{r.p95_ms}</td>
                    <td className="py-1.5 text-right font-mono">{r.max_ms}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollArea>
        )}
      </Card>

      <Card testId="errors" eyebrow="Errors" title={timings.server_errors.length === 0 ? "No server errors since the API started" : "Recent server errors"} subtitle={`${timings.refused} recent request${timings.refused === 1 ? " was" : "s were"} refused (invalid input, not found or not allowed). Details are in the API log.`}>
        {timings.server_errors.length > 0 && (
          <ul className="space-y-1 font-mono text-xs text-red-200">
            {timings.server_errors.map((e, i) => (
              <li key={i}>
                {when(e.at)} {e.method} {e.route} returned {e.status}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="What happens when you click Analyze" subtitle="The real pipeline, in order. Nothing is trained or stored per request.">
        <ol className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {info.pipeline.map((p, i) => (
            <li key={p.step} className="rounded-xl border border-white/10 p-4">
              <p className="text-sm font-semibold text-slate-100">
                <span className="mr-2 inline-flex h-6 w-6 items-center justify-center rounded-full bg-brand-600 text-xs text-white">{i + 1}</span>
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
              <div key={k} className="flex justify-between gap-4 border-b border-white/10 py-1.5">
                <dt className="text-slate-400">{k}</dt>
                <dd className="text-right font-medium text-slate-200">{v}</dd>
              </div>
            ))}
          </dl>
        </Card>
      )}

      <Card title="Honest notes">
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-300">
          {info.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
        <Link to="/models" className={`${buttonClass("quiet", "sm")} mt-4`}>
          See how well the models perform
        </Link>
      </Card>
    </div>
  );
}
