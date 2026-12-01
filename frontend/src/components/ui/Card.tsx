import type { ReactNode } from "react";
import Reveal from "../Reveal";

/** A working panel that fades in as it scrolls into view. */
export default function Card({ title, subtitle, children, testId, delay = 0, eyebrow }: { title?: string; subtitle?: string; children?: ReactNode; testId?: string; delay?: number; eyebrow?: string }) {
  return (
    <Reveal delay={delay}>
      <section className="glass p-6 md:p-7" data-testid={testId}>
        {eyebrow && <p className="label-eyebrow mb-1">{eyebrow}</p>}
        {title && <h2 className="text-lg font-semibold tracking-tight text-white">{title}</h2>}
        {subtitle && <p className="mb-4 mt-1 text-sm leading-relaxed text-slate-400">{subtitle}</p>}
        {children}
      </section>
    </Reveal>
  );
}
