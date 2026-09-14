import { useMemo } from 'react';
import { useCensoringByCategory, useHealth, useQuality } from '../../api/queries';
import type { CensoringByCategoryItem } from '../../api/types';
import { Card, Pill, Skeleton, Stat, type PillTone } from '../ui';
import { cn } from '../ui/cn';

const valueStatusTone: Record<string, PillTone> = {
  reported: 'low',
  zero: 'neutral',
  not_reported: 'info',
  unparsed: 'med',
};

const valueStatusLabel: Record<string, string> = {
  reported: 'Reported',
  zero: 'Zero',
  not_reported: 'Not reported',
  unparsed: 'Unparsed',
};

function n(v: number | null | undefined): string {
  return v == null ? '—' : v.toLocaleString();
}

function pct(v: number | null | undefined): string {
  return v == null ? '—' : `${(v * 100).toFixed(1)}%`;
}

/** Stacked composition bar for one category: reported / zero / not_reported
 * / rank_censored as proportions of ALL FOUR counts (not the same
 * denominator as `censoring_rate`, which excludes not_reported — see
 * backend/app/modules/pipeline/service.py's docstring). The stacked bar
 * answers "what does this category's data actually look like"; the pill
 * next to it reports the specific published metric. Every count defaults
 * to 0 rather than assuming presence — a category can legitimately have
 * zero cells in any one of the four states. */
function CensoringBar({ item }: { item: CensoringByCategoryItem }) {
  const reported = item.reported_cells ?? 0;
  const zero = item.zero_cells ?? 0;
  const notReported = item.not_reported_cells ?? 0;
  const rankCensored = item.rank_censored_cells ?? 0;
  const total = reported + zero + notReported + rankCensored;

  const segments = total > 0
    ? [
        { key: 'reported', n: reported, cls: 'bg-risk-low-fill' },
        // Was bg-surface-sunk — identical to this bar's own container
        // background (line below), so any "zero" portion was completely
        // invisible against it. bg-muted is a plain mid-gray, visible
        // against both the container and the other three fills.
        { key: 'zero', n: zero, cls: 'bg-muted' },
        { key: 'not_reported', n: notReported, cls: 'bg-accent-light' },
        { key: 'rank_censored', n: rankCensored, cls: 'bg-risk-high-fill' },
      ]
    : [];

  return (
    <div className="flex h-5 w-full overflow-hidden rounded-sm border border-border/10 bg-surface-sunk">
      {segments.map(
        (s) =>
          s.n > 0 && (
            <div
              key={s.key}
              className={cn('h-full', s.cls)}
              style={{ width: `${(s.n / total) * 100}%` }}
              title={`${valueStatusLabel[s.key] ?? s.key}: ${s.n.toLocaleString()}`}
            />
          ),
      )}
    </div>
  );
}

function CensoringByCategorySection() {
  const q = useCensoringByCategory();

  return (
    <Card density="comfortable">
      <Card.Header>
        <div>
          <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">Rank-censoring</p>
          <h2 className="text-h2 text-ink">Which categories are most rank-censored</h2>
          <p className="mt-1 max-w-3xl text-small text-ink-muted">
            NIH IDSR district tables publish only a top-N (usually top-10) ranking of the categories reported that
            week. A category absent from a specific table is not evidence of zero — it may simply not have ranked.
            That inferred state is <strong>rank-censored</strong>, distinct from <strong>not-reported</strong> (no
            data published at all). See <code className="rounded bg-surface-sunk px-1 py-0.5">docs/FINDING-rank-censoring.md</code>{' '}
            for the full methodology. Rate below = rank-censored ÷ (rank-censored + reported + zero); not-reported
            cells are shown but excluded from that denominator as a different epistemic state.
          </p>
        </div>
      </Card.Header>
      <Card.Body>
        {q.isLoading && <Skeleton className="h-64 w-full" />}
        {q.isError && <p className="text-body text-risk-high">Failed to load censoring breakdown. Is the backend running?</p>}
        {q.data && q.data.categories.length === 0 && (
          <p className="text-body text-ink-muted">
            No cells to assess in this mode — synthetic data has no rank-censoring by construction.
          </p>
        )}
        {q.data && q.data.categories.length > 0 && (
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-3 text-small text-ink-muted">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-risk-low-fill" /> Reported
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-muted" /> Zero
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-accent-light" /> Not reported
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-risk-high-fill" /> Rank-censored
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] border-collapse text-body">
                <thead>
                  <tr className="border-b border-border/10 text-left">
                    <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Category</th>
                    <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Composition</th>
                    <th className="px-3 py-2 text-right text-small font-black uppercase tracking-[0.08em] text-muted">
                      Censoring rate
                    </th>
                    <th className="px-3 py-2 text-right text-small font-black uppercase tracking-[0.08em] text-muted">
                      Reported
                    </th>
                    <th className="px-3 py-2 text-right text-small font-black uppercase tracking-[0.08em] text-muted">Zero</th>
                    <th className="px-3 py-2 text-right text-small font-black uppercase tracking-[0.08em] text-muted">
                      Not reported
                    </th>
                    <th className="px-3 py-2 text-right text-small font-black uppercase tracking-[0.08em] text-muted">
                      Rank-censored
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {q.data.categories.map((item) => (
                    <tr
                      key={item.category_id}
                      className={cn(
                        'border-b border-border/10 odd:bg-surface even:bg-surface-alt/40',
                        item.category_id === 'dengue' && 'bg-accent-wash/50',
                      )}
                    >
                      <td className="px-3 py-2 align-middle font-semibold text-ink-2">
                        {item.category_label}
                        {item.category_id === 'dengue' && (
                          <Pill tone="info" className="ml-2">
                            flagship
                          </Pill>
                        )}
                      </td>
                      <td className="px-3 py-2 align-middle">
                        <div className="w-48">
                          <CensoringBar item={item} />
                        </div>
                      </td>
                      <td className="px-3 py-2 text-right align-middle font-bold tabular-nums text-ink">
                        {pct(item.censoring_rate)}
                      </td>
                      <td className="px-3 py-2 text-right align-middle tabular-nums text-ink-muted">
                        {n(item.reported_cells)}
                      </td>
                      <td className="px-3 py-2 text-right align-middle tabular-nums text-ink-muted">{n(item.zero_cells)}</td>
                      <td className="px-3 py-2 text-right align-middle tabular-nums text-ink-muted">
                        {n(item.not_reported_cells)}
                      </td>
                      <td className="px-3 py-2 text-right align-middle tabular-nums text-ink-muted">
                        {n(item.rank_censored_cells)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Card.Body>
    </Card>
  );
}

function BuildSnapshotSection() {
  const q = useHealth();
  const stats = q.data;

  const defaultWeeks = useMemo(() => {
    const bySource = stats?.default_epiweek_by_source;
    if (!bySource) return [];
    return Object.entries(bySource);
  }, [stats]);

  return (
    <Card density="comfortable">
      <Card.Header>
        <div>
          <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">Build snapshot</p>
          <h2 className="text-h2 text-ink">What&apos;s loaded right now</h2>
          <p className="mt-1 max-w-3xl text-small text-ink-muted">
            This project has no job scheduler or run-history log — it is a batch-run academic pipeline, not a
            continuously scheduled system. This is a live read of the currently-loaded build (
            <code className="rounded bg-surface-sunk px-1 py-0.5">GET /api/health</code>), not a history of past
            runs.
          </p>
        </div>
      </Card.Header>
      <Card.Body>
        {q.isLoading && (
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            {Array.from({ length: 8 }).map((_, i) => (
              <Skeleton key={i} className="h-24 w-full" />
            ))}
          </div>
        )}
        {q.isError && <p className="text-body text-risk-high">Failed to load build snapshot. Is the backend running?</p>}
        {stats && (
          <>
            {stats.status !== 'ok' && (
              <div className="mb-3 rounded-md border border-risk-high/30 bg-risk-high-wash px-3 py-2 text-small text-risk-high">
                Build status: {stats.status}
              </div>
            )}
            <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
              <Stat label="Disease rows loaded" value={n(stats.disease_rows_loaded)} />
              <Stat label="Fact cells (district × week × category)" value={n(stats.fact_cells)} />
              <Stat label="Districts loaded" value={n(stats.districts_loaded)} />
              <Stat label="Categories loaded" value={n(stats.categories_loaded)} />
              <Stat label="Weeks loaded" value={n(stats.weeks_loaded)} />
              <Stat label="Build time" value={stats.build_seconds != null ? stats.build_seconds.toFixed(2) : '—'} unit="s" />
              <Stat label="Unmatched district rows" value={n(stats.district_rows_unmatched_pcode)} />
              <Stat label="Unmapped category rows" value={n(stats.district_rows_unmapped_category)} />
            </div>
            {defaultWeeks.length > 0 && (
              <div className="mt-3 flex flex-wrap items-center gap-2 text-small text-ink-muted">
                <span className="font-bold uppercase tracking-[0.08em] text-muted">Default epiweek by source:</span>
                {defaultWeeks.map(([source, week]) => (
                  <Pill key={source} tone="neutral">
                    {source}: {week}
                  </Pill>
                ))}
              </div>
            )}
          </>
        )}
      </Card.Body>
    </Card>
  );
}

function UnmatchedDistrictsList({ items }: { items: Array<{ district_raw: string; source: string | null; province: string | null; rows: number }> }) {
  if (items.length === 0) {
    return <p className="text-body text-ink-muted">No unmatched district strings in this mode.</p>;
  }
  return (
    <div className="max-h-72 overflow-auto rounded-md border border-border/10">
      <table className="w-full min-w-[480px] border-collapse text-body">
        <thead className="sticky top-0 z-10 bg-surface-sunk">
          <tr className="border-b border-border/10 text-left">
            {['District (raw)', 'Source', 'Province', 'Rows'].map((label) => (
              <th key={label} className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((r, i) => (
            <tr key={`${r.district_raw}-${i}`} className="border-b border-border/10 odd:bg-surface even:bg-surface-alt/40">
              <td className="px-3 py-2 font-semibold text-ink-2">{r.district_raw}</td>
              <td className="px-3 py-2 text-ink-muted">{r.source ?? '—'}</td>
              <td className="px-3 py-2 text-ink-muted">{r.province ?? '—'}</td>
              <td className="px-3 py-2 text-right tabular-nums text-ink-muted">{r.rows.toLocaleString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function UnmappedCategoriesList({ items }: { items: Array<{ category_raw: string; rows: number }> }) {
  if (items.length === 0) {
    return <p className="text-body text-ink-muted">No unmapped category strings in this mode.</p>;
  }
  return (
    <div className="max-h-72 overflow-auto rounded-md border border-border/10">
      <table className="w-full min-w-[360px] border-collapse text-body">
        <thead className="sticky top-0 z-10 bg-surface-sunk">
          <tr className="border-b border-border/10 text-left">
            {['Category (raw)', 'Rows'].map((label) => (
              <th key={label} className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((r, i) => (
            <tr key={`${r.category_raw}-${i}`} className="border-b border-border/10 odd:bg-surface even:bg-surface-alt/40">
              <td className="px-3 py-2 font-semibold text-ink-2">{r.category_raw}</td>
              <td className="px-3 py-2 text-right tabular-nums text-ink-muted">{r.rows.toLocaleString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DataQualitySection() {
  const q = useQuality();
  const data = q.data;

  const statusEntries = useMemo(() => {
    const status = data?.rows_by_value_status ?? {};
    return Object.entries(status).filter((entry): entry is [string, number] => entry[1] != null);
  }, [data]);

  const typeEntries = useMemo(() => {
    const typeBreakdown = data?.rows_by_value_type?.breakdown ?? {};
    return Object.entries(typeBreakdown).filter((entry): entry is [string, number] => entry[1] != null);
  }, [data]);

  const coverage = data?.epiweek_coverage_by_source ?? [];
  const unmatchedList = data?.district_matching?.unmatched_list ?? [];
  const unmappedTop20 = data?.category_mapping?.unmapped_top20 ?? [];

  return (
    <Card density="comfortable">
      <Card.Header>
        <div>
          <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">Data quality</p>
          <h2 className="text-h2 text-ink">Ingestion & resolution gaps</h2>
          <p className="mt-1 max-w-3xl text-small text-ink-muted">
            Rolled up from <code className="rounded bg-surface-sunk px-1 py-0.5">GET /api/quality</code> — the same
            deliberately-unhidden shortfalls the platform has always exposed. In synthetic mode these naturally read
            as ~100% reported/zero with empty unmatched/unmapped lists, since the synthetic panel has no gaps by
            construction.
          </p>
        </div>
      </Card.Header>
      <Card.Body>
        {q.isLoading && <Skeleton className="h-96 w-full" />}
        {q.isError && <p className="text-body text-risk-high">Failed to load data quality. Is the backend running?</p>}
        {data && (
          <div className="flex flex-col gap-5">
            <div>
              <h3 className="mb-2 text-small font-black uppercase tracking-[0.08em] text-muted">
                Raw rows by value status ({n(data.rows_total)} total)
              </h3>
              <div className="flex flex-wrap gap-2">
                {statusEntries.length === 0 && <p className="text-body text-ink-muted">No rows loaded.</p>}
                {statusEntries.map(([status, count]) => (
                  <Pill key={status} tone={valueStatusTone[status] ?? 'neutral'}>
                    {valueStatusLabel[status] ?? status}: {count.toLocaleString()}
                  </Pill>
                ))}
              </div>
            </div>

            <div>
              <h3 className="mb-2 text-small font-black uppercase tracking-[0.08em] text-muted">Rows by value type</h3>
              <div className="flex flex-wrap gap-2">
                {typeEntries.length === 0 && <p className="text-body text-ink-muted">No rows loaded.</p>}
                {typeEntries.map(([type, count]) => (
                  <Pill key={type} tone={type === 'count' ? 'low' : 'med'}>
                    {type}: {count.toLocaleString()}
                  </Pill>
                ))}
              </div>
            </div>

            <div>
              <h3 className="mb-2 text-small font-black uppercase tracking-[0.08em] text-muted">Epiweek coverage by source</h3>
              {coverage.length === 0 ? (
                <p className="text-body text-ink-muted">No per-source coverage in this mode.</p>
              ) : (
                <div className="overflow-x-auto rounded-md border border-border/10">
                  <table className="w-full min-w-[560px] border-collapse text-body">
                    <thead className="bg-surface-sunk">
                      <tr className="border-b border-border/10 text-left">
                        {['Source', 'Min week', 'Max week', 'Weeks', 'Rows'].map((label) => (
                          <th key={label} className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">
                            {label}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {coverage.map((c) => (
                        <tr key={c.source} className="border-b border-border/10 odd:bg-surface even:bg-surface-alt/40">
                          <td className="px-3 py-2 font-semibold text-ink-2">{c.source}</td>
                          <td className="px-3 py-2 text-ink-muted">{c.min_week}</td>
                          <td className="px-3 py-2 text-ink-muted">{c.max_week}</td>
                          <td className="px-3 py-2 text-right tabular-nums text-ink-muted">{c.n_weeks.toLocaleString()}</td>
                          <td className="px-3 py-2 text-right tabular-nums text-ink-muted">{c.n_rows.toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div>
                <h3 className="mb-2 text-small font-black uppercase tracking-[0.08em] text-muted">
                  Unmatched districts ({n(data.district_matching?.unmatched_distinct_strings)} strings ·{' '}
                  {n(data.district_matching?.unmatched_rows)} rows)
                </h3>
                <UnmatchedDistrictsList items={unmatchedList} />
              </div>
              <div>
                <h3 className="mb-2 text-small font-black uppercase tracking-[0.08em] text-muted">
                  Unmapped categories, top 20 ({n(data.category_mapping?.unmapped_distinct_strings)} strings ·{' '}
                  {n(data.category_mapping?.unmapped_rows)} rows)
                </h3>
                <UnmappedCategoriesList items={unmappedTop20} />
              </div>
            </div>
          </div>
        )}
      </Card.Body>
    </Card>
  );
}

export default function PipelineMonitorScreen() {
  return (
    <div className="flex flex-col gap-card-gap p-gutter">
      <div>
        <p className="text-body text-ink-muted">
          An honest, live view of pipeline build health and data quality — a snapshot of the current build, not a
          history of past runs.
        </p>
      </div>

      <BuildSnapshotSection />
      <CensoringByCategorySection />
      <DataQualitySection />
    </div>
  );
}
