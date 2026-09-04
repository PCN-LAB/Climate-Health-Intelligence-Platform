import { useEffect, useMemo, useState } from 'react';
import type { DiseaseForecastDistrict, ForecastDisease } from '../../api/types';
import { Card, Select } from '../ui';
import { cn } from '../ui/cn';
import { formatEpiWeekShort, formatEpiWeekLabel } from '../../utils/epiweek';
import { useDiseaseForecast } from './api';

const DISEASE_OPTIONS: Array<{ value: ForecastDisease; label: string }> = [
  { value: 'dengue', label: 'Dengue' },
  { value: 'malaria', label: 'Malaria' },
  { value: 'cholera', label: 'Cholera (AWD proxy)' },
  { value: 'ari', label: 'ARI (ALRI <5yrs proxy)' },
];

const HORIZON_OPTIONS = [1, 2, 4, 8].map((n) => ({ value: String(n), label: `${n} week${n > 1 ? 's' : ''}` }));

type SortKey = 'district' | 'province' | 'predicted' | 'baseline';
type SortDir = 'asc' | 'desc';

function fmt(n: number | null | undefined, digits = 1): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—';
  return n.toLocaleString(undefined, { maximumFractionDigits: digits });
}

/** The requested week (weeks_ahead 0) — every row is guaranteed to have at
 * least one forecast entry (horizon_weeks_available is always >= 1), but
 * never assume index 0 exists without checking; `forecast` could in
 * principle be empty if a future backend change allows it. */
function firstWeek(d: DiseaseForecastDistrict) {
  return d.forecast[0];
}

export default function DiseaseForecastPanel() {
  const [category, setCategory] = useState<ForecastDisease>('dengue');
  const [epiweek, setEpiweek] = useState<string | undefined>(undefined);
  const [horizonWeeks, setHorizonWeeks] = useState(4);
  const [query, setQuery] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('predicted');
  const [sortDir, setSortDir] = useState<SortDir>('desc');

  const forecastQ = useDiseaseForecast(category, epiweek, horizonWeeks);

  useEffect(() => {
    if (!epiweek && forecastQ.data?.epiweek) setEpiweek(forecastQ.data.epiweek);
  }, [forecastQ.data, epiweek]);

  const epiweekOptions = (forecastQ.data?.available_epiweeks ?? []).map((w) => ({
    value: w,
    label: formatEpiWeekLabel(w),
  }));

  const rows = useMemo(() => {
    const districts = forecastQ.data?.districts ?? [];
    const q = query.trim().toLowerCase();
    const filtered = q
      ? districts.filter((d) => d.district.toLowerCase().includes(q) || d.province.toLowerCase().includes(q))
      : districts;
    const sorted = [...filtered].sort((a, b) => {
      let cmp = 0;
      if (sortKey === 'district') cmp = a.district.localeCompare(b.district);
      else if (sortKey === 'province') cmp = a.province.localeCompare(b.province);
      else if (sortKey === 'predicted') {
        cmp = (firstWeek(a)?.l2_predicted_mean ?? -Infinity) - (firstWeek(b)?.l2_predicted_mean ?? -Infinity);
      } else {
        cmp = (firstWeek(a)?.l1_baseline_mean ?? -Infinity) - (firstWeek(b)?.l1_baseline_mean ?? -Infinity);
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });
    return sorted;
  }, [forecastQ.data, query, sortKey, sortDir]);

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
    { key: 'predicted', label: 'Predicted (L2 model)' },
    { key: 'baseline', label: 'L1 baseline' },
  ];

  return (
    <Card density="comfortable">
      <Card.Header>
        <div>
          <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">Disease drilldown</p>
          <h2 className="text-h2 text-ink">
            {DISEASE_OPTIONS.find((o) => o.value === category)?.label}: which districts, how likely, in what
            timeframe
          </h2>
          {forecastQ.data && (
            <p className="text-small text-ink-muted">
              As of {formatEpiWeekLabel(forecastQ.data.epiweek)} · projecting{' '}
              {forecastQ.data.horizon_weeks_available} of {forecastQ.data.horizon_weeks_requested} requested week
              {forecastQ.data.horizon_weeks_requested > 1 ? 's' : ''} ahead
              {forecastQ.data.horizon_weeks_available < forecastQ.data.horizon_weeks_requested
                ? ' (fewer available — near the end of the synthetic climate panel’s coverage)'
                : ''}
              .
            </p>
          )}
        </div>
      </Card.Header>
      <Card.Body>
        <div className="mb-4 flex flex-wrap items-end gap-4">
          <Select
            label="Disease"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value as ForecastDisease);
            }}
            className="min-w-[13rem]"
            options={DISEASE_OPTIONS}
          />
          <Select
            label="As-of epi-week"
            value={epiweek ?? ''}
            onChange={(e) => setEpiweek(e.target.value)}
            className="min-w-[10rem]"
            options={epiweekOptions}
            disabled={epiweekOptions.length === 0}
          />
          <Select
            label="Horizon"
            value={String(horizonWeeks)}
            onChange={(e) => setHorizonWeeks(Number(e.target.value))}
            className="min-w-[8rem]"
            options={HORIZON_OPTIONS}
          />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by district or province…"
            className="h-control w-56 rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
          />
        </div>

        {forecastQ.isLoading && <p className="text-body text-ink-muted">Loading…</p>}
        {forecastQ.isError && (
          <p className="text-body text-risk-high">
            Failed to load: {String((forecastQ.error as Error)?.message ?? forecastQ.error)}
          </p>
        )}
        {forecastQ.data && (
          <div className="max-h-[36rem] min-h-0 overflow-auto rounded-md border border-border/10">
            <table className="w-full min-w-[900px] border-collapse text-body">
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
                  <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">
                    Horizon (L2 predicted mean per week)
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((d) => (
                  <tr key={d.pcode} className="border-b border-border/10 odd:bg-surface even:bg-surface-alt/40">
                    <td className="px-3 py-2 font-semibold text-ink-2">{d.district}</td>
                    <td className="px-3 py-2 text-ink-muted">{d.province}</td>
                    <td className="px-3 py-2 tabular-nums text-ink">{fmt(firstWeek(d)?.l2_predicted_mean)}</td>
                    <td className="px-3 py-2 tabular-nums text-ink-muted">
                      {firstWeek(d)?.l1_baseline_mean === null || firstWeek(d)?.l1_baseline_mean === undefined
                        ? 'No history'
                        : fmt(firstWeek(d)?.l1_baseline_mean)}
                    </td>
                    <td className="px-3 py-2 text-small text-ink-muted">
                      <span className={cn('flex flex-wrap gap-x-2 gap-y-0.5', d.forecast.length <= 1 && 'text-muted')}>
                        {d.forecast.map((w) => (
                          <span key={w.epiweek} className="tabular-nums">
                            {formatEpiWeekShort(w.epiweek)}: {fmt(w.l2_predicted_mean)}
                          </span>
                        ))}
                      </span>
                    </td>
                  </tr>
                ))}
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-3 py-6 text-center text-body text-ink-muted">
                      No districts match the current filter.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </Card.Body>
    </Card>
  );
}
