import { buttonClass } from "./button";

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="animate-fade-in flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-red-400/40 bg-red-500/10 p-4 text-sm text-red-200">
      <span>{message}</span>
      {onRetry && (
        <button type="button" className={buttonClass("quiet", "sm")} onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

/** A placeholder block with the message shown below and read aloud to screen readers. */
export function LoadingState({ message }: { message: string }) {
  return (
    <div role="status" className="space-y-3">
      <div className="h-24 animate-pulse rounded-2xl bg-white/[0.05]" aria-hidden />
      <p className="text-sm text-slate-400">{message}</p>
    </div>
  );
}
