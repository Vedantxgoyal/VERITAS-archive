/** Page title in the two-weight style of the opening page: a light lead and a heavy ending. */
export default function PageHeader({ eyebrow, light, strong, subtitle }: { eyebrow: string; light: string; strong: string; subtitle: string }) {
  return (
    <div className="animate-fade-up">
      <p className="label-eyebrow">{eyebrow}</p>
      <h1 className="mt-2 text-4xl leading-tight tracking-tight text-white md:text-5xl">
        <span className="font-light">{light}</span> <span className="font-extrabold">{strong}</span>
      </h1>
      <p className="mt-3 max-w-2xl text-base leading-relaxed text-slate-300">{subtitle}</p>
    </div>
  );
}
