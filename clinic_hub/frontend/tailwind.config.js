/** Every colour comes from CSS custom properties set by the theme engine (no hard-coded colours). */
const token = (name) => 'rgb(var(--c-' + name + ') / <alpha-value>)'
const names = [
  'primary',
  'secondary',
  'accent',
  'background',
  'surface',
  'text',
  'muted',
  'border',
  'success',
  'warning',
  'danger',
  'info',
]
const on = ['primary', 'secondary', 'accent', 'danger', 'success', 'warning', 'info']

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,ts}'],
  darkMode: ['selector', '[data-mode="dark"]'],
  theme: {
    colors: {
      transparent: 'transparent',
      current: 'currentColor',
      ...Object.fromEntries(names.map((n) => [n, token(n)])),
      ...Object.fromEntries(on.map((n) => ['on-' + n, token('on-' + n)])),
    },
    fontFamily: {
      heading: 'var(--font-heading)',
      body: 'var(--font-body)',
      mono: 'ui-monospace, Menlo, Consolas, monospace',
    },
    borderRadius: {
      none: '0',
      sm: 'calc(var(--radius) * 0.5)',
      DEFAULT: 'var(--radius)',
      lg: 'calc(var(--radius) * 1.4)',
      full: '9999px',
    },
    borderWidth: { 0: '0', DEFAULT: 'var(--border-width)', 2: '2px', 4: '4px' },
    extend: {
      boxShadow: { card: 'var(--shadow)', pop: 'var(--shadow-pop)' },
      spacing: { gap: 'var(--space)', row: 'var(--row-h)' },
      fontSize: {
        base: ['var(--text-base)', '1.5'],
        sm: ['calc(var(--text-base) / var(--type-scale))', '1.45'],
        xs: ['calc(var(--text-base) / var(--type-scale) / var(--type-scale))', '1.4'],
        lg: ['calc(var(--text-base) * var(--type-scale))', '1.35'],
        xl: ['calc(var(--text-base) * var(--type-scale) * var(--type-scale))', '1.25'],
        '2xl': ['calc(var(--text-base) * var(--type-scale) * var(--type-scale) * var(--type-scale))', '1.15'],
      },
    },
  },
  plugins: [],
}
