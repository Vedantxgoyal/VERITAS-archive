export const MAX_COMPANIES = 6;

/** One colour per chosen company. None is green, amber or red: those mean risk level. */
const COLORS = ["#00d4ff", "#1677ff", "#b3b1e6", "#f5f7fa", "#5eead4", "#e879f9"];

export const colorOf = (position: number) => COLORS[position % COLORS.length];
/** A letter as well as a colour, so companies can be told apart without colour. */
export const letterOf = (position: number) => String.fromCharCode(65 + position);
export const shortName = (name: string) => name.replace(" (synthetic)", "");

export function Key({ position }: { position: number }) {
  return (
    <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold text-black" style={{ background: colorOf(position) }} aria-hidden>
      {letterOf(position)}
    </span>
  );
}
