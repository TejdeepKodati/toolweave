/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bg-canvas)",
        surface: "var(--bg-surface)",
        inset: "var(--bg-inset)",
        ivory: "var(--text-primary)",
        lichen: "var(--text-muted)",
        pine: "var(--border)",
        brass: "var(--primary)",
        emeraldMint: "var(--success)",
        amberWarn: "var(--warning)",
        coralDanger: "var(--danger)",
      },
      fontFamily: {
        display: ["Fraunces", "Georgia", "serif"],
        sans: ["DM Sans", "system-ui", "-apple-system", "sans-serif"],
        mono: ["Fira Code", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      screens: {
        studio: "968px",
      },
    },
  },
  plugins: [],
};
