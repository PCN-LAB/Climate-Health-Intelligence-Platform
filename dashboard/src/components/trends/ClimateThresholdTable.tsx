import { useMemo, useState } from 'react';
import type { ClimateThresholdDistrict } from '../../api/types';
import { Pill, type PillTone } from '../ui';
import { cn } from '../ui/cn';

interface Props {
  districts: ClimateThresholdDistrict[];
  metricLabel: string;
  opSymbol: string;
  thresholdValue: number;
  categoryLabel: string;
}

type SortKey = 'district' | 'province' | 'metric_value' | 'value' | 'status';
type SortDir = 'asc' | 'desc';

const statusTone: Record<string, PillTone> = {
  reported: 'low',
  zero: 'neutral',
  not_reported: 'info',
  rank_censored: 'med',
};

const statusLabel: Record<string, string> = {
  reported: 'Reported',
  zero: 'Zero',
  not_reported: 'Not reported',
  rank_censored: 'Rank-censored',
};

const statusRank: Record<string, number> = { reported: 0, zero: 1, rank_censored: 2, not_reported: 3 };

/**
 * Trends screen part B: renders every district returned by
 * GET /api/trends/climate-threshold, districts meeting the condition
 * visually distinguished (a filled "Met" pill + subtle row tint) from
 * those that don't — but every district stays in the table, including
 * rank-censored/not-reported ones, which get their own honest status pill
 * rather than being silently dropped or shown as "did not meet". A
 * district with no climate reading for this week always reads "meets: no,
 * no reading" rather than being coerced into either bucket.
 */
export default function ClimateThresholdTable({ districts, metricLabel, opSymbol, thresholdValue, categoryLabel }: Props) {
  const [query, setQuery] = useState('');
  const [onlyMet, setOnlyMet] = useState(false);
  const [sortKey, setSortKey] = useState<SortKey>('metric_value');
  const [sortDir, setSortDir] = useState<SortDir>('desc');

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    let filtered = q
      ? districts.filter((d) => d.district.toLowerCase().includes(q) || d.province.toLowerCase().includes(q))
      : districts;
    if (onlyMet) filtered = filtered.filter((d) => d.meets_condition);

    const sorted = [...filtered].sort((a, b) => {
      let cmp = 0;
      if (sortKey === 'district') cmp = a.district.localeCompare(b.district);
      else if (sortKey === 'province') cmp = a.province.localeCompare(b.province);
      else if (sortKey === 'status') cmp = statusRank[a.value_status] - statusRank[b.value_status];
      else if (sortKey === 'metric_value') {
        cmp = (a.metric_value ?? Number.NEGATIVE_INFINITY) - (b.metric_value ?? Number.NEGATIVE_INFINITY);
      } else {
        // 'value': reported/zero sort by the real number; rank-censored by
        // its upper bound (best information available); not-reported has
        // no ordering basis and always sorts last, never treated as 0.
        const rank = (r: ClimateThresholdDistrict) =>
          r.value_status === 'reported' || r.value_status === 'zero'
            ? (r.value ?? 0)
            : r.value_status === 'rank_censored'
              ? (r.upper_bound ?? 0) - 0.5
              : Number.NEGATIVE_INFINITY;
        cmp = rank(a) - rank(b);
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });
    return sorted;
  }, [districts, query, onlyMet, sortKey, sortDir]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir(key === 'district' || key === 'province' ? 'asc' : 'desc');
    }
  };

  const headers: Array<{ key: SortKey; label: string }> = [
    { key: 'district', label: 'District' },
    { key: 'province', label: 'Province' },
    { key: 'metric_value', label: metricLabel },
    { key: 'value', label: `${categoryLabel} value` },
    { key: 'status', label: 'Disease status' },
  ];

  const metCount = districts.filter((d) => d.meets_condition).length;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-body text-ink-muted">
          <span className="font-semibold text-ink-2">{metCount}</span> of {districts.length} districts met{' '}
          <span className="font-semibold text-ink-2">
            {metricLabel} {opSymbol} {thresholdValue}
          </span>
          {' · '}
          {rows.length} shown
        </p>
        <div className="flex items-center gap-2">
          <label className="flex items-center gap-2 text-small font-semibold text-ink-2">
            <input type="checkbox" checked={onlyMet} onChange={(e) => setOnlyMet(e.target.checked)} className="h-4 w-4 rounded accent-accent" />
            Only districts that met it
          </label>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by district or province…"
            className="h-8 w-56 rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
          />
        </div>
      </div>

      <div className="max-h-[32rem] min-h-0 overflow-auto rounded-md border border-border/10">
        <table className="w-full min-w-[720px] border-collapse text-body">
          <thead className="sticky top-0 z-10 bg-surface-sunk">
            <tr className="border-b border-border/10 text-left">
              {headers.map((h) => (
                <th key={h.key} className="px-3 py-2">
                  <button
                    type="button"
                    onClick={() => toggleSort(h.key)}
                    className="flex items-center gap-1 text-small font-black uppercase tracking-[0.08em] text-muted hover:text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
                    aria-sort={sortKey === h.key ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}
                  >
                    {h.label}
                    {sortKey === h.key && <span aria-hidden="true">{sortDir === 'asc' ? '▲' : '▼'}</span>}
                  </button>
                </th>
              ))}
              <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Condition</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const valueText =
                row.value_status === 'not_reported'
                  ? '—'
                  : row.value_status === 'rank_censored'
                    ? `≤${(row.upper_bound ?? 0).toLocaleString()}`
                    : (row.value ?? 0).toLocaleString();
              return (
                <tr
                  key={row.pcode}
                  className={cn(
                    'border-b border-border/10',
                    row.meets_condition ? 'bg-risk-high-wash/40' : 'odd:bg-surface even:bg-surface-alt/40',
                  )}
                >
                  <td className="px-3 py-2 font-semibold text-ink-2">{row.district}</td>
                  <td className="px-3 py-2 text-ink-muted">{row.province}</td>
                  <td className="px-3 py-2 tabular-nums text-ink">
                    {row.metric_value === null ? <span className="text-muted">No reading</span> : row.metric_value.toLocaleString()}
                  </td>
                  <td className="px-3 py-2 font-semibold text-ink tabular-nums">{valueText}</td>
                  <td className="px-3 py-2">
                    <Pill tone={statusTone[row.value_status] ?? 'neutral'}>{statusLabel[row.value_status] ?? row.value_status}</Pill>
                  </td>
                  <td className="px-3 py-2">
                    {row.metric_value === null ? (
                      <span className="text-small text-muted">No climate reading this week</span>
                    ) : row.meets_condition ? (
                      <Pill tone="high">Met</Pill>
                    ) : (
                      <span className="text-small text-muted">Not met</span>
                    )}
                  </td>
                </tr>
              );
            })}
            {rows.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-6 text-center text-body text-ink-muted">
                  No districts match the current filter.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
