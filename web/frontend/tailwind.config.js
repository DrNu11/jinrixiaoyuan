/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // 与 CSS 变量同名，Tailwind 工具类与变量共用一套色板
        bg: 'var(--background)',
        surface: 'var(--surface)',
        'surface-2': 'var(--surface-secondary)',
        ink: 'var(--text-primary)',
        muted: 'var(--text-secondary)',
        line: 'var(--border)',
        accent: 'var(--accent)',
        success: 'var(--success)',
        warning: 'var(--warning)',
        danger: 'var(--danger)',
      },
      fontFamily: {
        sans: ['-apple-system', 'BlinkMacSystemFont', '"SF Pro Display"', '"SF Pro Text"',
               'Inter', '"Segoe UI"', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      maxWidth: { shell: '1440px' },
      transitionDuration: { 160: '160ms', 200: '200ms', 240: '240ms' },
    },
  },
  plugins: [],
}
