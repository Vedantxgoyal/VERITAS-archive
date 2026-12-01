const BASE =
  "inline-flex items-center justify-center gap-2 rounded-full font-semibold transition duration-200 disabled:cursor-not-allowed disabled:opacity-50";

const VARIANT = {
  primary: "bg-brand-400 text-white hover:bg-brand-600",
  quiet: "text-ink ring-1 ring-white/20 hover:bg-white/10",
  danger: "text-red-300 ring-1 ring-red-400/30 hover:bg-red-500/10",
};

const SIZE = { sm: "px-4 py-2 text-sm", md: "px-6 py-3 text-sm", lg: "px-8 py-3.5 text-base" };

export const buttonClass = (variant: keyof typeof VARIANT = "primary", size: keyof typeof SIZE = "md") =>
  `${BASE} ${VARIANT[variant]} ${SIZE[size]}`;
