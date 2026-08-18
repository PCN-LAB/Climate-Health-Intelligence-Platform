import { useMemo } from 'react';
import { ComboChart, ScaleTypes } from '@carbon/charts-react';
import type { ComboChartOptions } from '@carbon/charts/interfaces';
import type { NationalTimeseriesPoint } from '../../api/types';

interface Props {
  points: NationalTimeseriesPoint[];
  categoryLabel: string;
  /** Trailing window to plot, in weeks. The national series spans 2015-W03 to
   *  2026-W31 (~600 weeks); drawing all of it compresses a decade into ~600px,
   *  which renders as an unreadable spike forest rather than an epi curve.
   *  Null plots everything. */
  windowWeeks?: number | null;
}

const CASES_GROUP = 'Total cases (national)';
const PRECIP_GROUP = 'Mean precipitation (mm)';

export default function NationalEpiChart({ points, categoryLabel, windowWeeks = 104 }: Props) {
  const visible = useMemo(
    () => (windowWeeks && points.length > windowWeeks ? points.slice(-windowWeeks) : points),
    [points, windowWeeks],
  );

  const data = useMemo(
    () => [
      ...visible.map((p) => ({ group: CASES_GROUP, date: p.week_start, value: p.total_cases })),
      ...visible.map((p) => ({ group: PRECIP_GROUP, date: p.week_start, value: p.precip_mean_mm })),
    ],
    [visible],
  );

  const options: ComboChartOptions = {
    // No `title` here on purpose: the enclosing Card already renders the heading,
    // and setting it again printed the same sentence twice, one above the other.
    axes: {
      bottom: { mapsTo: 'date', scaleType: ScaleTypes.TIME },
      left: { mapsTo: 'value', scaleType: ScaleTypes.LINEAR, title: 'Cases', correspondingDatasets: [CASES_GROUP] },
      right: {
        mapsTo: 'value',
        scaleType: ScaleTypes.LINEAR,
        title: 'Precipitation (mm)',
        correspondingDatasets: [PRECIP_GROUP],
      },
    },
    comboChartTypes: [
      { type: 'line', correspondingDatasets: [CASES_GROUP] },
      { type: 'area', correspondingDatasets: [PRECIP_GROUP], options: { points: { enabled: false }, opacity: 0.3 } },
    ],
    // Carbon Charts' default categorical ramp is purple/magenta, which clashes with
    // the CHIP mint palette and reads as a different product. Pin both series to the
    // audited brand tokens: accent green for cases, a muted blue for precipitation so
    // the two axes stay tellable apart for a low-colour-acuity reader.
    color: { scale: { [CASES_GROUP]: '#14683f', [PRECIP_GROUP]: '#3b6ea5' } },
    points: { radius: 1.5 },
    height: '320px',
    legend: { alignment: 'center' },
    toolbar: { enabled: false },
  };

  return (
    <div>
      {/* The visible heading lives on the enclosing Card, so the chart itself is
          labelled for assistive tech only — otherwise a screen reader meets an
          unnamed SVG. */}
      <div
        role="img"
        aria-label={`${categoryLabel}: national weekly cases against mean precipitation, most recent ${visible.length} weeks`}
      >
        <ComboChart data={data} options={options} />
      </div>
      {windowWeeks && points.length > windowWeeks ? (
        <p className="mt-1 text-small text-ink-muted">
          Showing the most recent {windowWeeks} weeks of {points.length.toLocaleString()} available.
        </p>
      ) : null}
    </div>
  );
}
