/** Two wide translucent rings that meet in the middle, drawn behind a headline. Decoration only. */
export default function OrbitalRings({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 760 390" fill="none" className={className} aria-hidden>
      <circle cx="195" cy="195" r="160" stroke="#1693c8" strokeOpacity="0.26" strokeWidth="62" />
      <circle cx="565" cy="195" r="160" stroke="#1693c8" strokeOpacity="0.26" strokeWidth="62" />
    </svg>
  );
}
