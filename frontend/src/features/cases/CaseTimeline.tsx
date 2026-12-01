import { fetchCaseEvents } from "@/api/client";
import Card from "@/components/ui/Card";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { useRequest } from "@/hooks/useRequest";
import { when } from "@/lib/format";

export default function CaseTimeline({ caseId, version }: { caseId: number; version: string }) {
  const { data, error, retry } = useRequest(`case-events:${caseId}:${version}`, () => fetchCaseEvents(caseId));
  return (
    <Card testId="case-timeline" eyebrow="Timeline" title="What happened" subtitle="Written by VERITAS when something changes. Newest first.">
      {error ? (
        <ErrorState message={error} onRetry={retry} />
      ) : !data ? (
        <LoadingState message="Loading the timeline..." />
      ) : (
        <ol className="space-y-0 border-l border-white/15 pl-4">
          {[...data.events].reverse().map((e) => (
            <li key={e.id} className="relative py-2">
              <span className="absolute -left-[1.32rem] top-3.5 h-2 w-2 rounded-full bg-glow" aria-hidden />
              <p className="text-sm text-slate-100">{e.detail}</p>
              <p className="text-xs text-slate-400">{when(e.at)}</p>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}
