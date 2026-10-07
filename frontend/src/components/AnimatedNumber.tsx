import { useCountUp } from "@/lib/motion";

/** A number that counts up to its value. `format` receives the in-flight value. */
export default function AnimatedNumber({ value, format, ms }: { value: number; format: (v: number) => string; ms?: number }) {
  const shown = useCountUp(value, ms);
  return <>{format(shown)}</>;
}
