export default function Limitations({ extra = [] }: { extra?: string[] }) {
  return (
    <section className="rounded-2xl border border-amber-500/40 bg-amber-500/10 p-6 text-sm text-amber-100" aria-labelledby="lim-title">
      <h2 id="lim-title" className="font-semibold">
        Research Prototype
      </h2>
      <p className="mt-1">
        VERITAS performs historical fraud-risk classification using retrospectively labelled data. It does not establish that a company
        committed fraud.
      </p>
      <p className="mt-2">
        The evaluation is affected by class imbalance, limited positive cases (145 in the test period), firm-size effects, and limited
        statistical power for small improvements. Scores are not calibrated probabilities.
      </p>
      {extra.length > 0 && (
        <ul className="mt-2 list-disc space-y-1 pl-5 text-amber-200">
          {extra.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
