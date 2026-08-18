import type { Config } from 'tailwindcss';

/**
 * CHIP Tailwind config — Tailwind 3.4.x (pinned: Node 18.19.1 on this box
 * cannot run Tailwind 4, which requires Node 20+; do not upgrade).
 *
 * Colours read CSS custom properties defined per-theme in
 * src/styles/tokens.css (`[data-theme="carbon"]` / `[data-theme="fluent"]`)
 * via `rgb(var(--x) / <alpha-value>)`, so `bg-surface/50` etc. work and a
 * single utility class re-skins automatically when the theme attribute on
 * <html> changes — no JS, no duplicate class lists per screen.
 *
 * Preflight is OFF (see corePlugins below) — see the comment there for why.
 */
function withOpacity(cssVar: string) {
  return ({ opacityValue }: { opacityValue?: string }) =>
    opacityValue === undefined
      ? `rgb(var(${cssVar}))`
      : `rgb(var(${cssVar}) / ${opacityValue})`;
}

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  // Tailwind's `dark:` variant is unused here — theme personality is driven
  // by the `data-theme="carbon"|"fluent"` attribute (see src/theme/), not
  // prefers-color-scheme. Left at the default so it doesn't collide with
  // anything a future dark MODE (as opposed to dark PERSONALITY) feature
  // might want.
  theme: {
    extend: {
      colors: {
        bg: withOpacity('--color-bg'),
        surface: withOpacity('--color-surface'),
        'surface-sunk': withOpacity('--color-surface-sunk'),
        'surface-alt': withOpacity('--color-surface-alt'),
        'surface-navy': withOpacity('--color-surface-navy'),
        'surface-navy-2': withOpacity('--color-surface-navy-2'),

        ink: withOpacity('--color-ink'),
        'ink-2': withOpacity('--color-ink-2'),
        'ink-muted': withOpacity('--color-ink-muted'),
        muted: withOpacity('--color-muted'),
        'on-navy': withOpacity('--color-on-navy'),
        'on-navy-muted': withOpacity('--color-on-navy-muted'),

        accent: withOpacity('--color-accent'),
        'accent-ink': withOpacity('--color-accent-ink'),
        'accent-wash': withOpacity('--color-accent-wash'),
        'accent-light': withOpacity('--color-accent-light'),
        'accent-deep': withOpacity('--color-accent-deep'),

        'risk-high': withOpacity('--color-risk-high'),
        'risk-high-wash': withOpacity('--color-risk-high-wash'),
        'risk-high-fill': withOpacity('--color-risk-high-fill'),
        'risk-med': withOpacity('--color-risk-med'),
        'risk-med-wash': withOpacity('--color-risk-med-wash'),
        'risk-med-fill': withOpacity('--color-risk-med-fill'),
        'risk-low': withOpacity('--color-risk-low'),
        'risk-low-wash': withOpacity('--color-risk-low-wash'),
        'risk-low-fill': withOpacity('--color-risk-low-fill'),

        border: withOpacity('--color-border'),
        focus: withOpacity('--color-focus'),
        'focus-on-dark': withOpacity('--color-focus-on-dark'),
      },
      // Type ramp: the lead explicitly asked to REDUCE heading sizes vs the
      // reference (its H1 renders ~34-40px). This is tighter and more
      // data-dense: h1 24 / h2 18 / h3 15 / body 14 / small 12, plus a
      // `display` size for KPI hero numbers (the one place a big number is
      // the point). Body floor is 14px; `small` (12px) is reserved for
      // non-essential metadata only — see tokens.css and the styleguide.
      fontSize: {
        display: ['28px', { lineHeight: '1.1', letterSpacing: '-0.02em', fontWeight: '700' }],
        h1: ['24px', { lineHeight: '1.25', letterSpacing: '-0.015em', fontWeight: '700' }],
        h2: ['18px', { lineHeight: '1.3', letterSpacing: '-0.01em', fontWeight: '700' }],
        h3: ['15px', { lineHeight: '1.4', fontWeight: '600' }],
        body: ['14px', { lineHeight: '1.55' }],
        small: ['12px', { lineHeight: '1.5' }],
      },
      fontFamily: {
        sans: ['var(--font-sans)'],
      },
      borderRadius: {
        sm: 'var(--radius-sm)',
        DEFAULT: 'var(--radius)',
        md: 'var(--radius-md)',
        lg: 'var(--radius-lg)',
        pill: 'var(--radius-pill)',
      },
      boxShadow: {
        sm: 'var(--shadow-sm)',
        DEFAULT: 'var(--shadow)',
        lg: 'var(--shadow-lg)',
      },
      spacing: {
        control: 'var(--control-h)',
        header: 'var(--header-h)',
        sidebar: 'var(--sidebar-w)',
        gutter: 'var(--content-gutter)',
        'card-gap': 'var(--card-gap)',
      },
      transitionDuration: {
        DEFAULT: 'var(--dur)',
        slow: 'var(--dur-slow)',
      },
      transitionTimingFunction: {
        DEFAULT: 'var(--ease)',
      },
      maxWidth: {
        app: '1680px',
      },
    },
  },
  corePlugins: {
    // Tailwind's Preflight resets margins on headings, strips default
    // button/list/table styling, forces border-box, etc. @carbon/react's
    // SCSS ships its OWN comprehensive reset and hand-tuned component
    // styles (cds--btn, cds--header, ...) that other workers are still
    // depending on while they migrate screens incrementally — Preflight
    // fighting Carbon for the same elements (button, h1..h6, ul/ol) is
    // exactly the kind of breakage the task called out to avoid or
    // document. DECISION: disable Preflight globally and instead apply
    // the couple of resets Tailwind utilities assume (box-sizing) via
    // src/styles/tailwind.css's own tiny `@layer base` block, scoped so
    // it cannot touch Carbon's rendering. Re-enable once Carbon is fully
    // removed from the app.
    preflight: false,
  },
  plugins: [],
} satisfies Config;
