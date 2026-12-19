/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./templates/**/*.html",
    "./**/forms.py",
    "./**/views.py",
  ],
  theme: {
    extend: {
      colors: {
        'matrix-bg': '#060b09',
        'matrix-bg-alt': '#09120e',
        'matrix-surface': 'rgba(8, 16, 13, 0.72)',
        'matrix-surface-solid': '#0c1813',
        'matrix-card': 'rgba(10, 20, 16, 0.75)',
        'neon-green': '#19f58b',
        'neon-hover': '#5dffb0',
        'neon-glow': 'rgba(25, 245, 139, 0.35)',
        'matrix-border': 'rgba(255, 255, 255, 0.08)',
        'matrix-border-hover': 'rgba(25, 245, 139, 0.45)',
        'matrix-border-glow': 'rgba(25, 245, 139, 0.65)',
        'matrix-muted': 'rgba(255, 255, 255, 0.78)',
        'matrix-subtle': 'rgba(255, 255, 255, 0.62)',
      },
      fontFamily: {
        'pixel': ['"Pixelify Sans"', 'monospace'],
        'silkscreen': ['"Pixelify Sans"', 'monospace'],
        'cinzel': ['"Space Grotesk"', 'sans-serif'],
        'minecraft': ['"Pixelify Sans"', 'monospace'],
        'display': ['"Space Grotesk"', 'sans-serif'],
        'tech': ['"Space Grotesk"', 'sans-serif'],
        'sans': ['"Space Grotesk"', '"Inter"', 'sans-serif'],
        'inter': ['"Inter"', 'sans-serif'],
        'mono': ['"JetBrains Mono"', 'monospace'],
      },
      borderRadius: {
        'panel': '16px',
        'card': '14px',
        'button': '12px',
      },
      boxShadow: {
        'neon': '0 0 24px rgba(25, 245, 139, 0.35)',
        'neon-lg': '0 0 40px rgba(25, 245, 139, 0.45)',
        'neon-sm': '0 0 14px rgba(25, 245, 139, 0.25)',
        'glass': '0 8px 32px rgba(0, 0, 0, 0.55)',
      },
    },
  },
  plugins: [],
};
