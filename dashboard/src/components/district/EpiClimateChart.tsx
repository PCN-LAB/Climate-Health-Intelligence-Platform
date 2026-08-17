import { ComboChart } from '@carbon/charts-react';
import { ScaleTypes } from '@carbon/charts-react';
import type { ComboChartOptions } from '@carbon/charts/interfaces';
import type { TimeseriesPoint } from '../../api/types';

interface Props {
  points: TimeseriesPoint[];
  categoryLabel: string;
  title?: string;
  height?: string;
}

const CASES_GROUP = 'Cases';
const PRECIP_GROUP = 'Precipitation (mm)';

export default function EpiClimateChart({ points, categoryLabel, title, height = '320px' }: Props) {
  const data = [
    // Not-reported AND rank-censored weeks are omitted from the Cases
    // series entirely (a real gap, in both cases — a rank-censored week's
    // true value is unknown, only bounded) rather than plotted as 0 —
    // Carbon Charts' path generator doesn't accept `null` values, and 0
    // would misrepresent "unknown" as "none".
    ...points
      .filter((p) => p.value_status === 'reported' || p.value_status === 'zero')
      .map((p) => ({ group: CASES_GROUP, date: p.week_start, value: p.value ?? 0 })),
    // Climate is independently complete/incomplete — omit only where the
    // backend legitimately has no climate join (pre-2020-W53), never plot
    // a fabricated 0.
    ...points
      .filter((p) => p.precip_sum_mm !== null && p.precip_sum_mm !== undefined)
      .map((p) => ({ group: PRECIP_GROUP, date: p.week_start, value: p.precip_sum_mm as number })),
  ];

  const options: ComboChartOptions = {
    title: title ?? `${categoryLabel}: cases vs. precipitation`,
    axes: {
      bottom: { mapsTo: 'date', scaleType: ScaleTypes.TIME },
      left: {
        mapsTo: 'value',
        scaleType: ScaleTypes.LINEAR,
        title: 'Cases',
        correspondingDatasets: [CASES_GROUP],
      },
      right: {
        mapsTo: 'value',
        scaleType: ScaleTypes.LINEAR,
        title: 'Precipitation (mm)',
        correspondingDatasets: [PRECIP_GROUP],
      },
    },
    comboChartTypes: [
      { type: 'simple-bar', correspondingDatasets: [CASES_GROUP] },
      { type: 'line', correspondingDatasets: [PRECIP_GROUP], options: { points: { enabled: false } } },
    ],
    height,
    legend: { alignment: 'center' },
    toolbar: { enabled: false },
  };

  return <ComboChart data={data} options={options} />;
}
