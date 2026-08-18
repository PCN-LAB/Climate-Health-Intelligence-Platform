// Single source of truth for every semantic text/background pair CHIP's
// Tailwind primitives are allowed to render. Consumed by two things that
// must never drift apart:
//   1. scripts/contrast-audit.mjs   (node, prints the pass/fail table)
//   2. src/components/styleguide/StyleGuideScreen.tsx (renders it live)
//
// Values are hex mirrors of the "R G B" triplets in src/styles/tokens.css.
// Colours are identical across both themes (carbon/fluent only change
// shape/spacing/elevation), so one table audits both.
//
// role controls the bar a pair must clear:
//   'body'  -> AAA, 7:1    (default body/value text, >=14px)
//   'small' -> AA-large, 4.5:1 (12px metadata only, never a required value)
//   'ui'    -> AA-large, 4.5:1 (button/pill labels — bold but under the
//              18.66px WCAG "large text" threshold, so held to the spec's
//              explicit 4.5:1 floor for large text / meaningful UI text)
//   'ring'  -> 3:1  (WCAG 1.4.11 non-text: focus rings, component outlines)

export const colors = {
  bg: '#f4f6f6',
  surface: '#ffffff',
  surfaceSunk: '#f1f4f2',
  surfaceAlt: '#eef3f0',
  surfaceNavy: '#10371f',
  surfaceNavy2: '#17512e',

  ink: '#192a22',
  ink2: '#294237',
  inkMuted: '#46564e',
  muted: '#61716a',
  onNavy: '#ffffff',
  onNavyMuted: '#a4baaf',

  accent: '#1a7f4f',
  accentInk: '#125c38',
  accentWash: '#e7f4ec',
  accentLight: '#5cba86',
  accentDeep: '#0f4c2f',

  riskHigh: '#972a2e',
  riskHighWash: '#fff0ec',
  riskMed: '#6f4b0a',
  riskMedWash: '#fbf3df',
  riskLow: '#195844',
  riskLowWash: '#dff0e7',
};

export const pairs = [
  { label: 'ink on bg', fg: colors.ink, bg: colors.bg, role: 'body' },
  { label: 'ink on surface', fg: colors.ink, bg: colors.surface, role: 'body' },
  { label: 'ink on surface-sunk', fg: colors.ink, bg: colors.surfaceSunk, role: 'body' },
  { label: 'ink-2 on surface', fg: colors.ink2, bg: colors.surface, role: 'body' },
  { label: 'ink-muted on surface (body copy)', fg: colors.inkMuted, bg: colors.surface, role: 'body' },
  { label: 'ink-muted on surface-sunk', fg: colors.inkMuted, bg: colors.surfaceSunk, role: 'body' },
  { label: 'ink-muted on bg', fg: colors.inkMuted, bg: colors.bg, role: 'body' },
  { label: 'muted on surface (12px metadata)', fg: colors.muted, bg: colors.surface, role: 'small' },
  { label: 'muted on surface-sunk (12px metadata)', fg: colors.muted, bg: colors.surfaceSunk, role: 'small' },
  { label: 'muted on bg (12px metadata)', fg: colors.muted, bg: colors.bg, role: 'small' },

  { label: 'accent-ink on surface (link/label text)', fg: colors.accentInk, bg: colors.surface, role: 'body' },
  { label: 'accent-ink on accent-wash (badge text)', fg: colors.accentInk, bg: colors.accentWash, role: 'body' },
  { label: 'white on accent-ink (primary button label)', fg: '#ffffff', bg: colors.accentInk, role: 'ui' },
  { label: 'white on accent-deep (button hover)', fg: '#ffffff', bg: colors.accentDeep, role: 'ui' },

  { label: 'on-navy on surface-navy (dark card heading)', fg: colors.onNavy, bg: colors.surfaceNavy, role: 'body' },
  { label: 'on-navy on surface-navy-2 (dark card gradient stop)', fg: colors.onNavy, bg: colors.surfaceNavy2, role: 'body' },
  { label: 'on-navy-muted on surface-navy (dark card sub-text)', fg: colors.onNavyMuted, bg: colors.surfaceNavy, role: 'small' },
  { label: 'on-navy-muted on surface-navy-2', fg: colors.onNavyMuted, bg: colors.surfaceNavy2, role: 'small' },
  { label: 'focus-on-dark (accent-light) on surface-navy — non-text ring', fg: colors.accentLight, bg: colors.surfaceNavy, role: 'ring' },

  { label: 'risk-high on surface (pill text)', fg: colors.riskHigh, bg: colors.surface, role: 'body' },
  { label: 'risk-high on risk-high-wash (pill fill)', fg: colors.riskHigh, bg: colors.riskHighWash, role: 'body' },
  { label: 'risk-med on surface (pill text)', fg: colors.riskMed, bg: colors.surface, role: 'body' },
  { label: 'risk-med on risk-med-wash (pill fill)', fg: colors.riskMed, bg: colors.riskMedWash, role: 'body' },
  { label: 'risk-low on surface (pill text)', fg: colors.riskLow, bg: colors.surface, role: 'body' },
  { label: 'risk-low on risk-low-wash (pill fill)', fg: colors.riskLow, bg: colors.riskLowWash, role: 'body' },

  { label: 'focus (accent-ink) on surface — non-text ring', fg: colors.accentInk, bg: colors.surface, role: 'ring' },
];

export function srgbToLinear(c) {
  const v = c / 255;
  return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
}

export function relativeLuminance(hex) {
  const h = hex.replace('#', '');
  const r = parseInt(h.slice(0, 2), 16);
  const g = parseInt(h.slice(2, 4), 16);
  const b = parseInt(h.slice(4, 6), 16);
  const [R, G, B] = [srgbToLinear(r), srgbToLinear(g), srgbToLinear(b)];
  return 0.2126 * R + 0.7152 * G + 0.0722 * B;
}

export function contrastRatio(hexA, hexB) {
  const L1 = relativeLuminance(hexA);
  const L2 = relativeLuminance(hexB);
  const [hi, lo] = L1 > L2 ? [L1, L2] : [L2, L1];
  return (hi + 0.05) / (lo + 0.05);
}

export const ROLE_TARGET = {
  body: 7.0, // WCAG AAA
  small: 4.5, // WCAG AA-large — 12px metadata only, never a required value
  ui: 4.5, // large/bold UI text (buttons, pills) per spec's explicit floor
  ring: 3.0, // WCAG 1.4.11 non-text contrast (focus rings, outlines)
};

export function auditPairs() {
  return pairs.map((p) => {
    const ratio = contrastRatio(p.fg, p.bg);
    const target = ROLE_TARGET[p.role];
    return { ...p, ratio, target, pass: ratio >= target };
  });
}
