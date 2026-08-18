#!/usr/bin/env node
// CHIP — WCAG contrast audit for the Tailwind design tokens.
//
// The lead asked to "double the colour contrast" for a 50+ audience;
// interpreted here as: WCAG AAA (7:1) for body text, AA-large (4.5:1)
// for 12px metadata and large/bold UI labels, and 3:1 for non-text
// focus rings / component outlines (WCAG 1.4.11). Every semantic
// text/background pair CHIP's primitives are allowed to use lives in
// src/theme/contrast-pairs.mjs — this script is just the runner.
//
// Usage: node scripts/contrast-audit.mjs

import { auditPairs, ROLE_TARGET } from '../src/theme/contrast-pairs.mjs';

const ROLE_DESC = {
  body: 'AAA 7:1  (body/value text)',
  small: 'AA  4.5:1 (12px metadata only)',
  ui: 'AA  4.5:1 (large/bold UI text)',
  ring: 'AA  3:1  (non-text ring/outline)',
};

const results = auditPairs();

const labelW = Math.max(...results.map((r) => r.label.length)) + 2;
const roleW = 30;

console.log('');
console.log('CHIP contrast audit — src/theme/contrast-pairs.mjs');
console.log('='.repeat(labelW + roleW + 24));
console.log(
  'PAIR'.padEnd(labelW) + 'TARGET'.padEnd(roleW) + 'RATIO'.padEnd(10) + 'RESULT',
);
console.log('-'.repeat(labelW + roleW + 24));

let failCount = 0;
for (const r of results) {
  const roleLabel = ROLE_DESC[r.role] ?? r.role;
  const ratioStr = `${r.ratio.toFixed(2)}:1`;
  const status = r.pass ? 'PASS' : 'FAIL';
  if (!r.pass) failCount += 1;
  console.log(
    r.label.padEnd(labelW) + roleLabel.padEnd(roleW) + ratioStr.padEnd(10) + status,
  );
}

console.log('-'.repeat(labelW + roleW + 24));
console.log(
  `${results.length} pairs checked, ${results.length - failCount} pass, ${failCount} fail.`,
);
console.log(
  `Targets: body=${ROLE_TARGET.body}:1 (AAA)  small/ui=${ROLE_TARGET.small}:1 (AA-large)  ring=${ROLE_TARGET.ring}:1 (WCAG 1.4.11)`,
);
console.log('');

if (failCount > 0) {
  console.error(`FAIL: ${failCount} pair(s) below target. Fix src/styles/tokens.css and src/theme/contrast-pairs.mjs together, then re-run.`);
  process.exit(1);
} else {
  console.log('PASS: every pair clears its target.');
}
