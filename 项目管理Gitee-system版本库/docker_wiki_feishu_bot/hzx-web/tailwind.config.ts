import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        github: {
          bg: "#0d1117",
          bg2: "#161b22",
          bg3: "#21262d",
          border: "#30363d",
          text: "#e6edf3",
          text2: "#8b949e",
          green: "#3fb950",
          red: "#f85149",
          blue: "#58a6ff",
          orange: "#d29922",
        },
      },
      maxWidth: {
        "page": "1280px",
      },
    },
  },
  plugins: [],
};

export default config;
