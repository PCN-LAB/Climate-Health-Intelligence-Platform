import type { NlpResolutionSummary, NlpStringCount } from '../../api/types';
import { Pill, type PillTone } from '../ui';

const statusTone: Record<string, PillTone> = {
  reported: 'low',
  zero: 'neutral',
  not_reported: 'info',
  unparsed: 'med',
};

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1.5">
      <h4 className="text-small font-black uppercase tracking-[0.08em] text-muted">{title}</h4>
      {children}
    </div>
  );
}

function StringList({ items, tone }: { items: NlpStringCount[]; tone: PillTone }) {
  if (items.length === 0) return <p className="text-small text-ink-muted">None</p>;
  return (
    <ul className="flex max-h-28 flex-col gap-1 overflow-auto">
      {items.map((s) => (
        <li key={s.raw} className="flex items-center justify-between gap-2 text-small text-ink-2">
          <span className="truncate font-semibold" title={s.raw}>
            &quot;{s.raw}&quot;
          </span>
          <Pill tone={tone}>{s.n_cells} cell{s.n_cells === 1 ? '' : 's'}</Pill>
        </li>
      ))}
    </ul>
  );
}

export default function ResolutionSummaryPanel({ summary }: { summary: NlpResolutionSummary }) {
  const methods = Object.entries(summary.district_match_methods).sort(
    ([a], [b]) => Number(a === 'unmatched') - Number(b === 'unmatched') || a.localeCompare(b),
  );
  const statuses = Object.entries(summary.value_status);
  return (
    <section aria-label="Resolution summary" className="flex flex-col gap-3 rounded-md border border-border/10 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-body font-black uppercase tracking-[0.08em] text-muted">Resolution summary</h3>
        {summary.conflicts > 0 ? (
          <Pill tone="high" title="Cells whose rows disagree on the resolution">
            ⚠ {summary.conflicts} conflict{summary.conflicts === 1 ? '' : 's'}
          </Pill>
        ) : (
          <Pill tone="low">No conflicts</Pill>
        )}
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Block title="District match (cells)">
          <div className="flex flex-wrap gap-1.5">
            {methods.map(([m, n]) => (
              <Pill key={m} tone={m === 'unmatched' ? 'high' : m.startsWith('manual') ? 'info' : 'neutral'}>
                {m === 'manual-excluded' ? 'excluded (manual)' : m}: {n}
              </Pill>
            ))}
            {methods.length === 0 && <span className="text-small text-ink-muted">No district cells</span>}
          </div>
        </Block>
        <Block title="Categories (cells)">
          <div className="flex flex-wrap gap-1.5">
            <Pill tone="low">mapped: {summary.category.mapped}</Pill>
            <Pill tone={summary.category.unmapped > 0 ? 'med' : 'neutral'}>unmapped: {summary.category.unmapped}</Pill>
          </div>
        </Block>
        <Block title="Value status (cells)">
          <div className="flex flex-wrap gap-1.5">
            {statuses.map(([s, n]) => (
              <Pill key={s} tone={statusTone[s] ?? 'neutral'}>
                {s}: {n}
              </Pill>
            ))}
          </div>
        </Block>
        <div className="hidden xl:block" />
        <Block title="Unresolved district strings">
          <StringList items={summary.unresolved_district_strings} tone="high" />
        </Block>
        <Block title="Unmapped category strings">
          <StringList items={summary.unmapped_category_strings} tone="med" />
        </Block>
      </div>
    </section>
  );
}
