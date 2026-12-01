/** Layered blue light on near-black. "hero" is the full effect; "workspace" is the quiet version for data pages. */
export default function AmbientBackground({ variant }: { variant: "hero" | "workspace" }) {
  return (
    <div className="ambient" data-variant={variant} aria-hidden>
      <span className="ambient-left" />
      <span className="ambient-deep" />
      <span className="ambient-fold" />
      <span className="ambient-right" />
    </div>
  );
}
