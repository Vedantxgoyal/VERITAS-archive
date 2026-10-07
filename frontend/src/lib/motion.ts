import { useEffect, useRef, useState } from "react";

/** True when the browser can animate and the user has not asked for reduced motion (false in tests). */
export const canAnimate = (): boolean =>
  typeof window !== "undefined" && typeof window.matchMedia === "function" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const easeOutCubic = (t: number) => 1 - Math.pow(1 - t, 3);

/**
 * Counts from 0 to `target` with an ease-out curve; returns `target` immediately when motion is off.
 * Timer-driven (not requestAnimationFrame) so it still finishes in a hidden or throttled tab, and a final
 * timeout guarantees the exact target value is shown.
 */
export function useCountUp(target: number, ms = 1100): number {
  const [value, setValue] = useState(canAnimate() ? 0 : target);
  useEffect(() => {
    if (!canAnimate()) {
      setValue(target);
      return;
    }
    const start = performance.now();
    const tick = setInterval(() => {
      const t = Math.min(1, (performance.now() - start) / ms);
      setValue(target * easeOutCubic(t));
      if (t >= 1) clearInterval(tick);
    }, 16);
    const done = setTimeout(() => {
      clearInterval(tick);
      setValue(target);
    }, ms + 60);
    return () => {
      clearInterval(tick);
      clearTimeout(done);
    };
  }, [target, ms]);
  return value;
}

/** Becomes true once the element scrolls into view (always true when motion is off). */
export function useInView<T extends HTMLElement>(): [React.RefObject<T>, boolean] {
  const ref = useRef<T>(null);
  const observable = canAnimate() && typeof IntersectionObserver !== "undefined";
  const [shown, setShown] = useState(!observable);
  useEffect(() => {
    if (!observable || !ref.current) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setShown(true);
          io.disconnect();
        }
      },
      { threshold: 0.05 },
    );
    io.observe(ref.current);
    // never leave content invisible if the observer does not fire (hidden tab, odd layouts)
    const safety = setTimeout(() => setShown(true), 2500);
    return () => {
      io.disconnect();
      clearTimeout(safety);
    };
  }, [observable]);
  return [ref, shown];
}

/** False for a moment after mount, so CSS transitions can run from the start state. */
export function useMounted(): boolean {
  const [on, setOn] = useState(!canAnimate());
  useEffect(() => {
    if (on) return;
    const id = setTimeout(() => setOn(true), 40);
    return () => clearTimeout(id);
  }, [on]);
  return on;
}
