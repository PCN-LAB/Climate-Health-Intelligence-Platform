import { useMemo } from 'react';
import { ComboChart, ScaleTypes } from '@carbon/charts-react';
import type { ComboChartOptions } from '@carbon/charts/interfaces';
import type { TimeseriesResponse } from '../../api/types';
import { DISTRICT_PALETTE } from './palette';

export type ClimateOverlayMetric = 'precip_sum_mm' | 'temp_mean';

interface SeriesInput {
  pcode: string;
  label: string;
  data: TimeseriesResponse | undefined;
}

interface Props {
  series: SeriesInput[];
  categoryLabel: string;
  climateMetric: ClimateOverlayMetric;
  showClimate: boolean;
  /** Same trailing-window convention as NationalEpiChart — the full series
   * can span ~600 weeks, which compresses to an unreadable spike forest. */
  windowWeeks?: number | null;
}

const CLIMATE_LABEL: Record<ClimateOverlayMetric, string> = {
  precip_sum_mm: 'Precipitation (mm)',
  temp_mean: 'Mean temperature (°C)',
};

/**
 * Cross-district trend comparison (Trends screen part A). Reuses the same
 * @carbon/charts ComboChart the Overview screen's NationalEpiChart already
 * uses — no new charting library — fed by one /api/timeseries response per
 * selected district (fetched client-side in parallel by
 * useTimeseriesMany; this component only shapes + renders what it's given).
 *
 * Disease lines sit on the left axis, one per district, colored from the
 * fixed DISTRICT_PALETTE (never cycled/reassigned — a district keeps its
 * color for as long as it stays selected, keyed by pcode below). The
 * optional climate overlay draws each district's precip/temp reading as a
 * low-opacity area on the right axis, same dual-axis shape as
 * NationalEpiChart, so a spike in one can be read against the other
 * in-place instead of needing a second chart.
 */
export default function DistrictComparisonChart({ series, categoryLabel, climateMetric, showClimate, windowWeeks = 156 }: Props) {
  const colorByPcode = useMemo(() => {
    const m = new Map<string, string>();
    series.forEach((s, i) => m.set(s.pcode, DISTRICT_PALETTE[i % DISTRICT_PALETTE.length]));
    return m;
  }, [series]);

  const { data, colorScale, groupsWithClimate } = useMemo(() => {
    const rows: Array<{ group: string; date: string; value: number }> = [];
    const scale: Record<string, string> = {};
    const climateGroups: string[] = [];

    for (const s of series) {
      if (!s.data) continue;
      const points = windowWeeks && s.data.points.length > windowWeeks ? s.data.points.slice(-windowWeeks) : s.data.points;
      const diseaseGroup = s.label;
      scale[diseaseGroup] = colorByPcode.get(s.pcode) ?? '#525252';
      for (const p of points) {
        if (p.value !== null && p.value !== undefined) {
          rows.push({ group: diseaseGroup, date: p.week_start, value: p.value });
        }
      }
      if (showClimate) {
        const climateGroup = `${s.label} — ${CLIMATE_LABEL[climateMetric]}`;
        climateGroups.push(climateGroup);
        scale[climateGroup] = colorByPcode.get(s.pcode) ?? '#525252';
        for (const p of points) {
          const v = p[climateMetric];
          if (v !== null && v !== undefined) {
            rows.push({ group: climateGroup, date: p.week_start, value: v });
          }
        }
      }
    }
    return { data: rows, colorScale: scale, groupsWithClimate: climateGroups };
  }, [series, windowWeeks, showClimate, climateMetric, colorByPcode]);

  const diseaseGroups = series.map((s) => s.label);
  const maxVisiblePoints = Math.max(0, ...series.map((s) => (s.data ? s.data.points.length : 0)));

  const options: ComboChartOptions = {
    axes: {
      bottom: { mapsTo: 'date', scaleType: ScaleTypes.TIME },
      left: {
        mapsTo: 'value',
        scaleType: ScaleTypes.LINEAR,
        title: `${categoryLabel} cases`,
        correspondingDatasets: diseaseGroups,
      },
      ...(showClimate
        ? {
            right: {
              mapsTo: 'value',
              scaleType: ScaleTypes.LINEAR,
              title: CLIMATE_LABEL[climateMetric],
              correspondingDatasets: groupsWithClimate,
            },
          }
        : {}),
    },
    comboChartTypes: [
      { type: 'line', correspondingDatasets: diseaseGroups },
      ...(showClimate
        ? [{ type: 'area' as const, correspondingDatasets: groupsWithClimate, options: { points: { enabled: false }, opacity: 0.18 } }]
        : []),
    ],
    color: { scale: colorScale },
    points: { radius: 1.5 },
    height: '360px',
    legend: { alignment: 'center' },
    toolbar: { enabled: false },
  };

  if (series.length === 0) {
    return <p className="text-body text-ink-muted">Select at least one district to compare.</p>;
  }

  return (
    <div>
      <div
        role="img"
        aria-label={`${categoryLabel} weekly cases for ${series.map((s) => s.label).join(', ')}${showClimate ? `, overlaid with ${CLIMATE_LABEL[climateMetric]}` : ''}`}
      >
        <ComboChart data={data} options={options} />
      </div>
      {windowWeeks && maxVisiblePoints > windowWeeks ? (
        <p className="mt-1 text-small text-ink-muted">Showing the most recent {windowWeeks} weeks of available history.</p>
      ) : null}
    </div>
  );
}
