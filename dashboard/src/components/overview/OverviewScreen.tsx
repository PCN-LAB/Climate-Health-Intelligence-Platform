import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMap, useMeta, useNationalTimeseries, useQuality, useTop } from '../../api/queries';
import { Card } from '../ui';
import { ControlBar } from '../controls/ControlBar';
import type { DateRangeValue } from '../controls/DateRangePopover';
import { formatDateRange } from '../controls/DateRangePopover';
import type { ViewMode } from '../controls/types';
import { parseEpiWeek, uniqueYears, formatEpiWeekLabel } from '../../utils/epiweek';
import NationalEpiChart from './NationalEpiChart';
import { KpiRow, type OverviewKpis } from './KpiRow';
import AlertsCard from './AlertsCard';

/** Coarse epi-week -> calendar-month approximation, used only to seed the
 * date popover's initial value before the national timeseries (which
 * carries real week_start dates) has loaded. Refined to an exact month
 * as soon as real data is available — see the effect below. */
function approxMonthFromWeek(week: number): number {
  return Math.min(11, Math.max(0, Math.floor((week - 1) / 4.345)));
}

const PREFERRED_DEFAULT_CATEGORY = 'dengue';

export default function OverviewScreen() {
  const metaQ = useMeta();
  const qualityQ = useQuality();

  const [mode, setMode] = useState<ViewMode>('disease');
  const [category, setCategory] = useState<string | undefined>();
  const [region, setRegion] = useState<string | null>(null); // province pcode, null = all
  const [dateRange, setDateRange] = useState<DateRangeValue | null>(null);
  const userEditedRange = useRef(false);

  // Default category: dengue if present (it's the platform's flagship
  // rank-censoring case study — see docs/FINDING-rank-censoring.md — so
  // it's a genuinely representative default, not a cherry-picked "nice"
  // one), else the first real disease, else whatever meta returns first.
  useEffect(() => {
    if (category || !metaQ.data?.categories.length) return;
    const cats = metaQ.data.categories;
    const preferred = cats.find((c) => c.id === PREFERRED_DEFAULT_CATEGORY);
    const firstDisease = cats.find((c) => c.kind === 'disease');
    setCategory((preferred ?? firstDisease ?? cats[0]).id);
  }, [metaQ.data, category]);

  // Seed the date-range popover from meta.default_epiweek (NEVER
  // weeks[weeks.length-1] — that tail is climate-only, see
  // API-CONTRACT.md's closing warning) as soon as meta loads.
  useEffect(() => {
    if (dateRange || !metaQ.data?.default_epiweek) return;
    const p = parseEpiWeek(metaQ.data.default_epiweek);
    if (!p) return;
    const m = approxMonthFromWeek(p.week);
    setDateRange({ year: p.year, monthFrom: m, monthTo: m });
  }, [metaQ.data, dateRange]);

  const years = useMemo(() => (metaQ.data ? uniqueYears(metaQ.data.weeks) : []), [metaQ.data]);

  const nationalQ = useNationalTimeseries(category);

  // Refine the approximate seed above to the EXACT calendar month of
  // default_epiweek once real week_start dates are available, but only
  // until the user has actually opened and applied the popover once —
  // after that, their choice is the source of truth.
  useEffect(() => {
    if (userEditedRange.current || !nationalQ.data || !metaQ.data?.default_epiweek) return;
    const pt = nationalQ.data.points.find((p) => p.epiweek === metaQ.data!.default_epiweek);
    if (!pt) return;
    const d = new Date(pt.week_start);
    const year = d.getUTCFullYear();
    const m = d.getUTCMonth();
    setDateRange((prev) => (prev && prev.year === year && prev.monthFrom === m && prev.monthTo === m ? prev : { year, monthFrom: m, monthTo: m }));
  }, [nationalQ.data, metaQ.data]);

  // The single epiweek that anchors the KPI/map/top-districts snapshot:
  // the latest real point inside the selected year+month range, capped at
  // default_epiweek so we never wander into the climate-only tail. Falls
  // back to default_epiweek itself when the range has no data (e.g. a
  // month before this category's coverage begins).
  const snapshotEpiweek = useMemo(() => {
    const fallback = metaQ.data?.default_epiweek ?? metaQ.data?.weeks?.[metaQ.data.weeks.length - 1] ?? '';
    if (!dateRange || !nationalQ.data || !fallback) return fallback;
    const start = Date.UTC(dateRange.year, dateRange.monthFrom, 1);
    const end = Date.UTC(dateRange.year, dateRange.monthTo + 1, 0, 23, 59, 59);
    const inRange = nationalQ.data.points.filter((p) => {
      const t = Date.parse(p.week_start);
      return t >= start && t <= end && p.epiweek <= fallback;
    });
    return inRange.length ? inRange[inRange.length - 1].epiweek : fallback;
  }, [dateRange, nationalQ.data, metaQ.data]);

  const currentQ = useMap(category, snapshotEpiweek || undefined);
  // Fetch a deep list so client-side region filtering (the live API has no
  // region query param on /api/top — see API-CONTRACT.md) still leaves
  // enough rows to fill the panel.
  const topQ = useTop(snapshotEpiweek || undefined, category, 50);

  const provinces = metaQ.data?.provinces ?? [];
  const regionName = region ? (provinces.find((p) => p.pcode === region)?.name ?? null) : null;

  const filteredFeatures = useMemo(() => {
    const features = currentQ.data?.features ?? [];
    return regionName ? features.filter((f) => f.province === regionName) : features;
  }, [currentQ.data, regionName]);

  const kpis: OverviewKpis | null = useMemo(() => {
    if (!currentQ.data) return null;
    // 'reported' and 'zero' are both real observations; 'not_reported' and
    // 'rank_censored' carry value: null and are NEVER coerced into the sum
    // (see docs/UI-REDESIGN-SPEC.md §2 point 2 — never COALESCE to 0).
    const reportedCases = filteredFeatures
      .filter((f) => f.value_status === 'reported' || f.value_status === 'zero')
      .reduce((sum, f) => sum + (f.value ?? 0), 0);
    const districtsReported = filteredFeatures.filter((f) => f.value_status === 'reported').length;
    const rankCensored = filteredFeatures.filter((f) => f.value_status === 'rank_censored').length;
    const notReported = filteredFeatures.filter((f) => f.value_status === 'not_reported').length;
    return { reportedCases, districtsReported, districtsTotal: filteredFeatures.length, rankCensored, notReported };
  }, [currentQ.data, filteredFeatures]);

  const topItems = useMemo(() => {
    if (!topQ.data) return undefined;
    if (!regionName) return topQ.data.items.slice(0, 8);
    const pcodeToProvince = new Map((currentQ.data?.features ?? []).map((f) => [f.pcode, f.province]));
    return topQ.data.items.filter((i) => pcodeToProvince.get(i.pcode) === regionName).slice(0, 8);
  }, [topQ.data, regionName, currentQ.data]);

  const categoryLabel = metaQ.data?.categories.find((c) => c.id === category)?.label ?? '';
  const regionLabel = regionName ?? 'All regions';
  const epiweekLabel = snapshotEpiweek ? formatEpiWeekLabel(snapshotEpiweek) : '—';

  if (metaQ.isLoading) {
    return <div className="p-gutter text-body text-ink-muted">Loading…</div>;
  }
  if (metaQ.isError) {
    return (
      <div className="p-gutter">
        <Card tone="surface" className="border-risk-high/30 bg-risk-high-wash p-4 text-risk-high">
          Failed to load metadata from the API. Is the backend running?
        </Card>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-card-gap p-gutter">
      <ControlBar
        mode={mode}
        onModeChange={setMode}
        categories={metaQ.data?.categories ?? []}
        category={category ?? ''}
        onCategoryChange={setCategory}
        provinces={provinces}
        region={region}
        onRegionChange={setRegion}
        years={years}
        dateRange={dateRange ?? { year: new Date().getFullYear(), monthFrom: 0, monthTo: 0 }}
        onDateRangeApply={(v) => {
          userEditedRange.current = true;
          setDateRange(v);
        }}
        quality={qualityQ.data}
      />

      <KpiRow kpis={kpis} categoryLabel={categoryLabel} />

      <div className="grid grid-cols-1 gap-card-gap lg:grid-cols-[1.7fr_0.8fr]">
        {/* Primary: most area, strongest surface (spec §1.4) — larger
            column share, a heavier shadow/ring than any other card on the
            screen, expressed via Card's own density prop rather than
            one-off spacing. */}
        <Card density="comfortable" className="border-t-[3px] border-t-accent-ink shadow-lg ring-1 ring-accent-ink/10">
          <Card.Header>
            <div>
              <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">
                {mode === 'climate' ? 'Climate condition' : 'National risk landscape'}
              </p>
              <h2 className="text-h2 text-ink">
                {mode === 'climate'
                  ? `Climate signal behind ${categoryLabel || '…'}`
                  : `${categoryLabel || '…'}: national epi curve vs. climate`}
              </h2>
              <p className="text-small text-ink-muted">
                {regionLabel} · anchored on {epiweekLabel} · range {dateRange ? formatDateRange(dateRange) : '—'}
              </p>
            </div>
          </Card.Header>
          <Card.Body>
            {mode === 'climate' && (
              <p className="mb-2 rounded bg-surface-sunk px-3 py-2 text-small text-ink-muted">
                Climate-first framing shown here; a full climate-threshold search (pick a condition, see which
                districts met it) lives in{' '}
                <Link to="/trends" className="font-bold text-accent-ink underline underline-offset-2 hover:no-underline">
                  Trends
                </Link>
                . The chart below is the same real data as Disease-first.
              </p>
            )}
            {nationalQ.data ? (
              <NationalEpiChart points={nationalQ.data.points} categoryLabel={categoryLabel} />
            ) : nationalQ.isLoading ? (
              <p className="text-body text-ink-muted">Loading national epi curve…</p>
            ) : (
              <p className="text-body text-ink-muted">National epi curve unavailable.</p>
            )}
            <p className="mt-2 text-small text-muted">
              Totals include only districts with a reported value that week — rank-censored and not-reported
              districts are excluded, not zeroed, so this can undercount substantially during heavy rank-censoring
              (see the KPI row above and docs/FINDING-rank-censoring.md).
            </p>
          </Card.Body>
        </Card>

        {/* Secondary: narrower, quieter — no elevated shadow/ring. */}
        <AlertsCard
          items={topItems}
          isLoading={topQ.isLoading}
          categoryLabel={categoryLabel}
          regionLabel={regionLabel}
          epiweekLabel={epiweekLabel}
        />
      </div>
    </div>
  );
}
