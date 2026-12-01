/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        void: "#050609",
        deep: "#080A0F",
        surface: "#0C1018",
        elevated: "#111722",
        ink: "#F5F7FA",
        mute: "#A7B0C0",
        // Identity colours. Risk meaning stays with emerald (low), amber (medium) and red (high).
        brand: {
          200: "#BFE4FF",
          300: "#82CBFF",
          400: "#1568E0", // filled buttons: white text stays above 4.5:1
          500: "#1677FF",
          600: "#0B4DB3",
          800: "#27236A",
          900: "#071D48",
        },
        glow: "#00D4FF",
        raise: "#4FE0FF", // a contribution that raises a score
        lower: "#B3B1E6", // a contribution that lowers it
      },
      fontFamily: {
        sans: ['"Manrope Variable"', "Manrope", "Segoe UI", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
