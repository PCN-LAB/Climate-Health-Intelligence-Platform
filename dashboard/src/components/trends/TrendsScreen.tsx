import { useEffect, useMemo, useState } from 'react';
import { useClimateThreshold, useMap, useMeta, useTimeseriesMany } from '../../api/queries';
import type { ClimateMetric, ClimateThresholdOp } from '../../api/types';
import { Card, MultiSelect, Select, SegmentedControl, Switch } from '../ui';
import DistrictComparisonChart, { type ClimateOverlayMetric } from './DistrictComparisonChart';
import ClimateThresholdTable from './ClimateThresholdTable';
import { formatEpiWeekLabel } from '../../utils/epiweek';
import { MAX_COMPARISON_DISTRICTS } from './palette';

const PREFERRED_DEFAULT_CATEGORY = 'dengue';

type Section = 'compare' | 'threshold';

// Only the two climate columns /api/timeseries actually carries per point
// (precip_sum_mm, temp_mean — see backend/app/modules/timeseries/service.py)
// are offered for part A's overlay; part B's threshold search can use the
// full climate_dim allow-list since it hits the new endpoint directly.
const COMPARISON_CLIMATE_OPTIONS: Array<{ value: ClimateOverlayMetric; label: string }> = [
  { value: 'precip_sum_mm', label: 'Precipitation' },
  { value: 'temp_mean', label: 'Mean temperature' },
];

const THRESHOLD_METRIC_OPTIONS: Array<{ value: ClimateMetric; label: string }> = [
  { value: 'precip_sum_mm', label: 'Precipitation sum (mm)' },
  { value: 'precip_days_gt1mm', label: 'Days with precip > 1mm' },
  { value: 'precip_sum_mm_roll4w_sum', label: 'Precipitation, 4-week rolling sum (mm)' },
  { value: 'temp_max_mean', label: 'Mean daily max temperature (°C)' },
  { value: 'temp_min_mean', label: 'Mean daily min temperature (°C)' },
  { value: 'temp_mean', label: 'Mean temperature (°C)' },
  { value: 'rh_mean', label: 'Mean relative humidity (%)' },
  { value: 'et0_mean', label: 'Mean reference evapotranspiration (mm)' },
  { value: 'heat_stress_days_ge40c', label: 'Heat-stress days (≥40°C)' },
];

const OP_OPTIONS: Array<{ value: ClimateThresholdOp; label: string }> = [
  { value: 'gt', label: '> greater than' },
  { value: 'gte', label: '≥ at least' },
  { value: 'lt', label: '< less than' },
  { value: 'lte', label: '≤ at most' },
];

const OP_SYMBOL: Record<ClimateThresholdOp, string> = { gt: '>', gte: '≥', lt: '<', lte: '≤' };

export default function TrendsScreen() {
  const metaQ = useMeta();
  const [section, setSection] = useState<Section>('compare');

  const [category, setCategory] = useState<string | undefined>();
  useEffect(() => {
    if (category || !metaQ.data?.categories.length) return;
    const cats = metaQ.data.categories;
    const preferred = cats.find((c) => c.id === PREFERRED_DEFAULT_CATEGORY);
    const firstDisease = cats.find((c) => c.kind === 'disease');
    setCategory((preferred ?? firstDisease ?? cats[0]).id);
  }, [metaQ.data, category]);

  const categoryLabel = metaQ.data?.categories.find((c) => c.id === category)?.label ?? '';

  // District roster: reuse /api/map (already returns every district, per
  // API-CONTRACT.md) purely to harvest the pcode/district/province list —
  // no new endpoint for a district picker.
  const rosterQ = useMap(category, metaQ.data?.default_epiweek ?? undefined);
  const districtOptions = useMemo(
    () =>
      (rosterQ.data?.features ?? [])
        .map((f) => ({ value: f.pcode, label: `${f.district} (${f.province})` }))
        .sort((a, b) => a.label.localeCompare(b.label)),
    [rosterQ.data],
  );

  // ---- Part A: cross-district comparison ---------------------------------
  const [selectedPcodes, setSelectedPcodes] = useState<string[]>([]);
  const [climateOverlayMetric, setClimateOverlayMetric] = useState<ClimateOverlayMetric>('precip_sum_mm');
  const [showClimateOverlay, setShowClimateOverlay] = useState(true);

  // Default selection: first 3 districts once the roster loads, so the
  // chart isn't empty on first paint.
  useEffect(() => {
    if (selectedPcodes.length || districtOptions.length === 0) return;
    setSelectedPcodes(districtOptions.slice(0, 3).map((o) => o.value));
  }, [districtOptions, selectedPcodes.length]);

  const cappedSelection = selectedPcodes.slice(0, MAX_COMPARISON_DISTRICTS);
  const seriesResults = useTimeseriesMany(cappedSelection, category);
  const comparisonSeries = cappedSelection.map((pcode, i) => ({
    pcode,
    label: districtOptions.find((o) => o.value === pcode)?.label.replace(/\s*\([^)]*\)$/, '') ?? pcode,
    data: seriesResults[i]?.data,
  }));

  // ---- Part B: climate-threshold search -----------------------------------
  const [thresholdMetric, setThresholdMetric] = useState<ClimateMetric>('precip_sum_mm');
  const [thresholdOp, setThresholdOp] = useState<ClimateThresholdOp>('gt');
  const [thresholdValue, setThresholdValue] = useState<number>(50);
  const [thresholdEpiweek, setThresholdEpiweek] = useState<string | undefined>();

  useEffect(() => {
    if (!thresholdEpiweek && metaQ.data?.default_epiweek) setThresholdEpiweek(metaQ.data.default_epiweek);
  }, [metaQ.data, thresholdEpiweek]);

  const thresholdQ = useClimateThreshold(thresholdMetric, thresholdOp, thresholdValue, thresholdEpiweek, category);
  const thresholdMetricLabel = THRESHOLD_METRIC_OPTIONS.find((m) => m.value === thresholdMetric)?.label ?? thresholdMetric;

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
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-body text-ink-muted">Compare districts side by side, or search for districts that met a climate condition.</p>
        </div>
        <SegmentedControl
          aria-label="Trends section"
          value={section}
          onChange={setSection}
          options={[
            { value: 'compare', label: 'Compare districts' },
            { value: 'threshold', label: 'Climate-threshold search' },
          ]}
        />
      </div>

      {section === 'compare' && (
        <Card density="comfortable">
          <Card.Header>
            <div>
              <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">Cross-district comparison</p>
              <h2 className="text-h2 text-ink">{categoryLabel || '…'}: overlaid epi curves</h2>
              <p className="text-small text-ink-muted">
                {comparisonSeries.length} of {MAX_COMPARISON_DISTRICTS}-max districts selected
              </p>
            </div>
          </Card.Header>
          <Card.Body>
            <div className="mb-4 flex flex-wrap items-end gap-4">
              <Select
                label="Category"
                value={category ?? ''}
                onChange={(e) => setCategory(e.target.value)}
                className="min-w-[13rem]"
                options={(metaQ.data?.categories ?? []).map((c) => ({ value: c.id, label: c.label }))}
              />
              <MultiSelect
                label="Districts"
                selectedValues={selectedPcodes}
                onChange={setSelectedPcodes}
                options={districtOptions}
                className="w-80"
              />
              <div className="flex flex-col gap-1">
                <span className="text-small font-bold uppercase tracking-[0.08em] text-muted">Climate overlay</span>
                <Switch checked={showClimateOverlay} onChange={setShowClimateOverlay} label="Show climate overlay" />
              </div>
              {showClimateOverlay && (
                <Select
                  label="Climate metric"
                  value={climateOverlayMetric}
                  onChange={(e) => setClimateOverlayMetric(e.target.value as ClimateOverlayMetric)}
                  className="min-w-[11rem]"
                  options={COMPARISON_CLIMATE_OPTIONS}
                />
              )}
            </div>

            {selectedPcodes.length > MAX_COMPARISON_DISTRICTS && (
              <p className="mb-2 rounded bg-surface-sunk px-3 py-2 text-small text-ink-muted">
                Showing the first {MAX_COMPARISON_DISTRICTS} of {selectedPcodes.length} selected districts — more than that stops
                being readable on one chart.
              </p>
            )}

            <DistrictComparisonChart
              series={comparisonSeries}
              categoryLabel={categoryLabel}
              climateMetric={climateOverlayMetric}
              showClimate={showClimateOverlay}
            />

            <p className="mt-2 text-small text-muted">
              Gaps in a district's line mean rank-censored or not-reported weeks (see the district-detail screen for the exact
              status) — never zeroed or interpolated.
            </p>
          </Card.Body>
        </Card>
      )}

      {section === 'threshold' && (
        <Card density="comfortable">
          <Card.Header>
            <div>
              <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">Climate-threshold search</p>
              <h2 className="text-h2 text-ink">
                Which districts had {thresholdMetricLabel.toLowerCase()} {OP_SYMBOL[thresholdOp]} {thresholdValue}
                {thresholdEpiweek ? `, ${formatEpiWeekLabel(thresholdEpiweek)}` : ''}?
              </h2>
              <p className="text-small text-ink-muted">Every district is shown, including rank-censored / not-reported ones for {categoryLabel || '…'}.</p>
            </div>
          </Card.Header>
          <Card.Body>
            <div className="mb-4 flex flex-wrap items-end gap-4">
              <Select
                label="Climate metric"
                value={thresholdMetric}
                onChange={(e) => setThresholdMetric(e.target.value as ClimateMetric)}
                className="min-w-[16rem]"
                options={THRESHOLD_METRIC_OPTIONS}
              />
              <Select
                label="Condition"
                value={thresholdOp}
                onChange={(e) => setThresholdOp(e.target.value as ClimateThresholdOp)}
                className="min-w-[10rem]"
                options={OP_OPTIONS}
              />
              <div className="flex flex-col gap-1">
                <label className="text-small font-bold uppercase tracking-[0.08em] text-muted" htmlFor="threshold-value">
                  Threshold value
                </label>
                <input
                  id="threshold-value"
                  type="number"
                  value={thresholdValue}
                  onChange={(e) => setThresholdValue(Number(e.target.value))}
                  className="h-control w-32 rounded border border-border/20 bg-surface px-3 text-body font-semibold text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
                />
              </div>
              <Select
                label="Epiweek"
                value={thresholdEpiweek ?? ''}
                onChange={(e) => setThresholdEpiweek(e.target.value)}
                className="min-w-[10rem]"
                options={(metaQ.data?.weeks ?? []).map((w) => ({ value: w, label: formatEpiWeekLabel(w) }))}
              />
              <Select
                label="Disease/syndrome"
                value={category ?? ''}
                onChange={(e) => setCategory(e.target.value)}
                className="min-w-[13rem]"
                options={(metaQ.data?.categories ?? []).map((c) => ({ value: c.id, label: c.label }))}
              />
            </div>

            {thresholdQ.isLoading && <p className="text-body text-ink-muted">Loading…</p>}
            {thresholdQ.isError && (
              <p className="text-body text-risk-high">Failed to load: {String((thresholdQ.error as Error)?.message ?? thresholdQ.error)}</p>
            )}
            {thresholdQ.data && (
              <ClimateThresholdTable
                districts={thresholdQ.data.districts}
                metricLabel={thresholdMetricLabel}
                opSymbol={OP_SYMBOL[thresholdOp]}
                thresholdValue={thresholdValue}
                categoryLabel={categoryLabel}
              />
            )}
          </Card.Body>
        </Card>
      )}
    </div>
  );
}
