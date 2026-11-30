import type { Config } from "tailwindcss";

/**
 * Design tokens taken from the Figma file "Healthspan Passport UI".
 *
 * The existing components were written with Tailwind's default slate / gray /
 * blue / amber / emerald palettes. Rather than rewriting every class, those
 * palettes are re-pointed at the Figma colours so the whole app follows the
 * design, and new semantic tokens (`brand`, `sidebar`, `ink`, `surface`) are
 * available for new work.
 */
const ink = {
  50: "#f4f7f6", // page background
  100: "#eaf0ee",
  200: "#e4ece9", // hairline borders
  300: "#cfdcd8",
  400: "#9bb0ab",
  500: "#71827f", // muted text
  600: "#566865",
  700: "#3d5350",
  800: "#24403c",
  900: "#17302d", // headings
  950: "#0f2321",
};

const teal = {
  50: "#eef8f5",
  100: "#e1f3ee", // positive chip background
  200: "#bfe3d9",
  300: "#8fcdbd",
  400: "#4fa896",
  500: "#1f8c7d",
  600: "#167c70", // primary action
  700: "#11655b",
  800: "#0f4f48",
  900: "#153a36", // sidebar
};

const info = {
  50: "#eaf2fa", // neutral chip background
  100: "#dbe8f5",
  200: "#bcd3e8",
  300: "#93b7d4",
  400: "#6397bc",
  500: "#4a82ad",
  600: "#386f9e", // neutral chip text
  700: "#2d5a82",
  800: "#254a6b",
  900: "#1c3a54",
};

const warm = {
  50: "#fff2e7", // review chip background
  100: "#ffe6cf",
  200: "#f8d0a8",
  300: "#eebb85",
  400: "#de9a5c",
  500: "#d28547",
  600: "#c97639", // review chip text
  700: "#a95f2c",
  800: "#8c4f25",
  900: "#6f3f1f",
  950: "#4f2b15",
};

const good = {
  50: "#e8f6f1",
  100: "#e1f3ee",
  200: "#b9e0d3",
  300: "#8bc9b4",
  400: "#5aae92",
  500: "#368f70", // progress fill
  600: "#2d7e62",
  700: "#26745a",
  800: "#1d5d49",
  900: "#174a3b",
};

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Re-pointed default palettes
        slate: ink,
        gray: ink,
        blue: teal,
        indigo: info,
        amber: warm,
        yellow: warm,
        orange: warm,
        emerald: good,
        green: good,
        // Semantic tokens
        surface: "#f4f7f6",
        sidebar: {
          DEFAULT: "#153a36",
          active: "#28534d",
          muted: "#8bafa5",
          text: "#b7cbc5",
          accent: "#8be0ca",
        },
        brand: teal,
        ink,
      },
      fontFamily: {
        sans: [
          "Inter Variable",
          "Inter",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
      },
      borderRadius: {
        md: "10px",
        lg: "14px",
        xl: "17px",
        "2xl": "20px",
      },
      boxShadow: {
        xs: "0 1px 2px rgba(23, 48, 45, 0.04)",
        sm: "0 1px 2px rgba(23, 48, 45, 0.04), 0 2px 8px rgba(23, 48, 45, 0.04)",
        DEFAULT: "0 2px 4px rgba(23, 48, 45, 0.05), 0 6px 16px rgba(23, 48, 45, 0.06)",
        lg: "0 8px 24px rgba(23, 48, 45, 0.10)",
        xl: "0 16px 40px rgba(23, 48, 45, 0.14)",
      },
    },
  },
  plugins: [],
};

export default config;
