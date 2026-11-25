/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        hevika: {
          darkest: '#05070d',
          dark: '#0a0e17',
          surface: '#0f172a',
          surfaceLight: '#1e293b',
          border: 'rgba(56, 189, 248, 0.15)',
          borderHover: 'rgba(56, 189, 248, 0.4)',
          cyan: '#00f0ff',
          electric: '#0ea5e9',
          glow: 'rgba(0, 240, 255, 0.25)',
        }
      },
      fontFamily: {
        sans: ['Inter', 'Segoe UI', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'Consolas', 'monospace'],
      },
      boxShadow: {
        'glow-cyan': '0 0 25px -5px rgba(0, 240, 255, 0.25)',
        'glow-subtle': '0 0 15px -3px rgba(14, 165, 233, 0.15)',
      }
    },
  },
  plugins: [],
}
