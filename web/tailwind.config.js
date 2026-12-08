/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        zwei: {
          bg: 'var(--zwei-bg)',
          surface: 'var(--zwei-surface)',
          surfaceAlt: 'var(--zwei-surface-alt)',
          text: 'var(--zwei-text)',
          muted: 'var(--zwei-text-muted)',
          primary: 'var(--zwei-primary)',
          primaryDeep: 'var(--zwei-primary-deep)',
          border: 'var(--zwei-border)',
          income: 'var(--zwei-income)',
          expense: 'var(--zwei-expense)',
          warning: 'var(--zwei-warning)',
        },
      },
    },
  },
  plugins: [],
};
