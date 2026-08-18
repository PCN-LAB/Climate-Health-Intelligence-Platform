import { auditPairs, ROLE_TARGET } from '../../theme/contrast-pairs.mjs';

const ROLE_DESC: Record<string, string> = {
  body: 'AAA 7:1',
  small: 'AA 4.5:1',
  ui: 'AA 4.5:1',
  ring: '3:1',
};

/**
 * Same data + same math as scripts/contrast-audit.mjs (imported from the
 * shared src/theme/contrast-pairs.mjs) so this table can never drift from
 * what `node scripts/contrast-audit.mjs` prints on the command line.
 */
export function ContrastTable() {
  const results = auditPairs();
  const failCount = results.filter((r) => !r.pass).length;

  return (
    <div className="overflow-x-auto rounded-md border border-border/10">
      <table className="w-full min-w-[720px] border-collapse text-body">
        <thead>
          <tr className="border-b border-border/10 bg-surface-sunk text-left">
            <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Pair</th>
            <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Target</th>
            <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Ratio</th>
            <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Result</th>
          </tr>
        </thead>
        <tbody>
          {results.map((r) => (
            <tr key={r.label} className="border-b border-border/10 last:border-0">
              <td className="px-3 py-2 text-ink-2">{r.label}</td>
              <td className="px-3 py-2 text-ink-muted">{ROLE_DESC[r.role] ?? r.role}</td>
              <td className="px-3 py-2 font-mono tabular-nums text-ink-2">{r.ratio.toFixed(2)}:1</td>
              <td className="px-3 py-2">
                <span
                  className={
                    r.pass
                      ? 'inline-flex items-center gap-1 font-bold text-risk-low'
                      : 'inline-flex items-center gap-1 font-bold text-risk-high'
                  }
                >
                  <span aria-hidden="true">{r.pass ? '●' : '▲'}</span>
                  {r.pass ? 'PASS' : 'FAIL'}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="border-t border-border/10 bg-surface-sunk px-3 py-2 text-small text-ink-muted">
        {results.length} pairs checked, {results.length - failCount} pass, {failCount} fail. Targets — body
        text: AAA {ROLE_TARGET.body}:1, 12px metadata / large UI text: AA {ROLE_TARGET.small}:1, non-text
        rings: {ROLE_TARGET.ring}:1 (WCAG&nbsp;1.4.11). Reproduce with{' '}
        <code className="rounded bg-surface px-1 py-0.5 font-mono">node scripts/contrast-audit.mjs</code>.
      </p>
    </div>
  );
}
