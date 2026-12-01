import { useEffect, useRef, useState, type ReactNode } from "react";

interface Props {
  /** read aloud when the area receives keyboard focus */
  label: string;
  className?: string;
  children: ReactNode;
}

/** A box that may scroll. Only while its content does not fit can it be reached with Tab and scrolled with the keys. */
export default function ScrollArea({ label, className = "overflow-x-auto", children }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [scrolls, setScrolls] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const check = () => setScrolls(el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1);
    check();
    if (typeof ResizeObserver === "undefined") return;
    const watcher = new ResizeObserver(check);
    watcher.observe(el);
    for (const child of el.children) watcher.observe(child);
    return () => watcher.disconnect();
  }, [children]);

  return (
    <div ref={ref} className={className} {...(scrolls ? { tabIndex: 0, role: "region", "aria-label": label } : {})}>
      {children}
    </div>
  );
}
