import { useMemo, useState } from 'react';
import type { MapFeatureValue } from '../../api/types';
import { PROVISIONAL_PARENT_MAP } from '../../utils/geojoin';
import { Pill, type PillTone } from '../ui';
import { cn } from '../ui/cn';

interface Props {
  features: MapFeatureValue[];
  categoryLabel: string;
  epiweekLabel: string;
  scaleModeLabel: string;
  /** pcodes present in the API data but with no matching GeoJSON polygon —
   * the 4 provisional districts (Hub, Surab, S. Waziristan Upper/Lower).
   * They must still appear here, flagged, never silently dropped. */
  unmatchedPcodes: Set<string>;
  onSelectDistrict: (pcode: string) => void;
}

type SortKey = 'district' | 'province' | 'value' | 'status';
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

/** Status rank used only for sort order — reported first (most actionable),
 * then zero, rank-censored, not-reported. Not a value comparison. */
const statusRank: Record<string, number> = { reported: 0, zero: 1, rank_censored: 2, not_reported: 3 };

/**
 * Accessible / low-bandwidth mode: the same choropleth data as a plain
 * Tailwind table. This is also the ONLY view that can show the 4
 * provisional districts (real data, no polygon) without inventing a place
 * to draw them on the map — see docs/UI-REDESIGN-SPEC.md §2 point 5.
 */
export default function DataTableView({
  features,
  categoryLabel,
  epiweekLabel,
  scaleModeLabel,
  unmatchedPcodes,
  onSelectDistrict,
}: Props) {
  const [query, setQuery] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('value');
  const [sortDir, setSortDir] = useState<SortDir>('desc');

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = q
      ? features.filter((f) => f.district.toLowerCase().includes(q) || f.province.toLowerCase().includes(q))
      : features;
    const sorted = [...filtered].sort((a, b) => {
      let cmp = 0;
      if (sortKey === 'district') cmp = a.district.localeCompare(b.district);
      else if (sortKey === 'province') cmp = a.province.localeCompare(b.province);
      else if (sortKey === 'status') cmp = statusRank[a.value_status] - statusRank[b.value_status];
      else {
        // Sorting by value: reported/zero rows carry a real number and sort
        // by it; rank-censored rows sort by their upper bound (the best
        // information available); not-reported rows have no ordering basis
        // and always sort last, regardless of direction — never treated as 0.
        const rank = (r: MapFeatureValue) =>
          r.value_status === 'reported' || r.value_status === 'zero'
            ? (r.value ?? 0)
            : r.value_status === 'rank_censored'
              ? (r.upper_bound ?? 0) - 0.5 // just under its bound, above nothing
              : Number.NEGATIVE_INFINITY;
        cmp = rank(a) - rank(b);
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });
    return sorted;
  }, [features, query, sortKey, sortDir]);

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
    { key: 'value', label: 'Value' },
    { key: 'status', label: 'Status' },
  ];

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-body text-ink-muted">
          {categoryLabel} — {epiweekLabel} · <span className="font-semibold text-ink-2">{scaleModeLabel}</span> ·{' '}
          {rows.length} district{rows.length === 1 ? '' : 's'}
        </p>
        <label className="flex items-center gap-2">
          <span className="sr-only">Filter by district or province</span>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by district or province…"
            className="h-8 w-64 rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
          />
        </label>
      </div>

      <div className="min-h-0 flex-1 overflow-auto rounded-md border border-border/10">
        <table className="w-full min-w-[640px] border-collapse text-body">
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
              <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Geometry</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const noPolygon = unmatchedPcodes.has(row.pcode);
              const valueText =
                row.value_status === 'not_reported'
                  ? '—'
                  : row.value_status === 'rank_censored'
                    ? `≤${(row.upper_bound ?? 0).toLocaleString()}`
                    : (row.value ?? 0).toLocaleString();
              return (
                <tr
                  key={row.pcode}
                  tabIndex={0}
                  onClick={() => onSelectDistrict(row.pcode)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectDistrict(row.pcode);
                    }
                  }}
                  className={cn(
                    'cursor-pointer border-b border-border/10 odd:bg-surface even:bg-surface-alt/40',
                    'hover:bg-accent-wash focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus',
                  )}
                >
                  <td className="px-3 py-2 font-semibold text-ink-2">{row.district}</td>
                  <td className="px-3 py-2 text-ink-muted">{row.province}</td>
                  <td className="px-3 py-2 font-semibold text-ink tabular-nums">{valueText}</td>
                  <td className="px-3 py-2">
                    <Pill tone={statusTone[row.value_status] ?? 'neutral'}>{statusLabel[row.value_status] ?? row.value_status}</Pill>
                  </td>
                  <td className="px-3 py-2 text-small text-ink-muted">
                    {PROVISIONAL_PARENT_MAP[row.pcode] ? (
                      <Pill tone="info" title={PROVISIONAL_PARENT_MAP[row.pcode].note}>
                        Provisional · {PROVISIONAL_PARENT_MAP[row.pcode].parentName}
                      </Pill>
                    ) : noPolygon ? (
                      <Pill tone="med">No boundary geometry</Pill>
                    ) : (
                      <span className="text-muted">Mapped</span>
                    )}
                  </td>
                </tr>
              );
            })}
            {rows.length === 0 && (
              <tr>
                <td colSpan={5} className="px-3 py-6 text-center text-body text-ink-muted">
                  No districts match &quot;{query}&quot;.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
