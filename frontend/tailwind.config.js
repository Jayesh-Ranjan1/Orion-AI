// Purpose: configure Tailwind CSS content scanning for the frontend.

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        orion: {
          background: "#080914",
          secondary: "#141024",
          card: "#141024",
          border: "#2D2F4A",
          purple: "#6D28D9",
          violet: "#A855F7",
          gold: "#F5C46A",
          green: "#10B981",
          red: "#EF4444",
        },
      },
      boxShadow: {
        "orion-purple": "0 0 40px rgba(109, 40, 217, 0.24)",
        "orion-gold": "0 0 42px rgba(245, 196, 106, 0.2)",
      },
    },
  },
  plugins: [],
};