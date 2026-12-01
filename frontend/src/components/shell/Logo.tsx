/** Two meeting rings, the same motif as the opening page. */
export default function Logo({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden>
      <circle cx="11" cy="16" r="7.5" stroke="#1677ff" strokeWidth="4" />
      <circle cx="21" cy="16" r="7.5" stroke="#00d4ff" strokeOpacity="0.75" strokeWidth="4" />
    </svg>
  );
}
