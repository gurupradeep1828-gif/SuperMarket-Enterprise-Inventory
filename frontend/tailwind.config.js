/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#0B1424",
          900: "#101C32",
          800: "#172B45",
          700: "#243B5C",
        },
        emerald: {
          brand: "#087F5B",
          "brand-hover": "#066649",
        },
        surface: {
          canvas: "#F4F6F9",
          card: "#FFFFFF",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "sans-serif"],
      },
    },
  },
  plugins: [],
};
