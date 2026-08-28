import { Link } from 'react-router-dom';
import { Button, InlineLoading, Tag, Tile } from '@carbon/react';
import { Close, Launch } from '@carbon/icons-react';
import { useDistrict, useTimeseries } from '../../api/queries';
import EpiClimateChart from './EpiClimateChart';
import { formatEpiWeekLabel } from '../../utils/epiweek';

interface Props {
  pcode: string;
  category: string;
  categoryLabel: string;
  /** Active data-source filter (undefined = "All sources") — passed through
   * to /api/timeseries so the epi curve matches whatever source the map is
   * currently scoped to. */
  source?: string;
  onClose: () => void;
}

export default function DistrictPanel({ pcode, category, categoryLabel, source, onClose }: Props) {
  const districtQ = useDistrict(pcode);
  const seriesQ = useTimeseries(pcode, category, source);

  return (
    <aside className="chip-district-panel" aria-label="District detail">
      <div className="chip-district-panel-header">
        <div>
          <h3>{districtQ.data?.district ?? pcode}</h3>
          <span style={{ color: 'var(--cds-text-secondary)', fontSize: '0.8rem' }}>
            {districtQ.data?.province}
          </span>
        </div>
        <Button kind="ghost" hasIconOnly iconDescription="Close" renderIcon={Close} onClick={onClose} size="sm" />
      </div>

      {districtQ.isLoading && <InlineLoading description="Loading district…" />}
      {districtQ.isError && <p>Could not load district detail.</p>}

      {districtQ.data && (
        <>
          <Tile>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>{categoryLabel}, latest week ({formatEpiWeekLabel(districtQ.data.latest_epiweek)})</span>
            </div>
            <div style={{ fontSize: '1.75rem', fontWeight: 600 }}>
              {(() => {
                const cat = districtQ.data.categories.find((c) => c.id === category);
                if (!cat || cat.value_status === 'not_reported') return 'Not reported';
                if (cat.value_status === 'rank_censored') return `Rank-censored (≤${cat.upper_bound ?? 0})`;
                return cat.value?.toLocaleString() ?? 0;
              })()}
            </div>
            {(() => {
              const cat = districtQ.data.categories.find((c) => c.id === category);
              if (!cat?.is_cumulative) return null;
              return (
                <div style={{ marginTop: '0.375rem', fontSize: '0.75rem', color: 'var(--cds-support-warning, #b28600)' }}>
                  ℹ️ Cumulative total (weeks {cat.cumulative_start_week ?? 1}–{cat.cumulative_end_week ?? '?'}):{' '}
                  {cat.value?.toLocaleString() ?? 0} cases — not a single-week count.
                </div>
              );
            })()}
          </Tile>

          <div className="chip-section-title">Top categories this week</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
            {[...districtQ.data.categories]
              .sort((a, b) => (b.value ?? -1) - (a.value ?? -1))
              .slice(0, 6)
              .map((c) => (
                <Tag
                  key={c.id}
                  type={c.value_status === 'not_reported' ? 'gray' : c.value_status === 'rank_censored' ? 'warm-gray' : 'blue'}
                >
                  {c.label}:{' '}
                  {c.value_status === 'not_reported'
                    ? 'NR'
                    : c.value_status === 'rank_censored'
                      ? `≤${c.upper_bound ?? 0}`
                      : (c.value ?? 0)}
                </Tag>
              ))}
          </div>

          <div className="chip-section-title">Data quality (full history, all categories)</div>
          <QualityBar
            reported={districtQ.data.quality.reported}
            zero={districtQ.data.quality.zero}
            notReported={districtQ.data.quality.not_reported}
            rankCensored={districtQ.data.quality.rank_censored ?? 0}
          />

          <div className="chip-section-title">Epi curve &amp; climate context</div>
          {seriesQ.data ? (
            <EpiClimateChart points={seriesQ.data.points} categoryLabel={categoryLabel} height="260px" />
          ) : (
            <InlineLoading description="Loading time series…" />
          )}

          <div style={{ marginTop: '1.5rem' }}>
            <Link to={`/district/${pcode}`}>
              <Button kind="tertiary" size="sm" renderIcon={Launch}>
                Open full district page
              </Button>
            </Link>
          </div>
        </>
      )}
    </aside>
  );
}

export function QualityBar({
  reported,
  zero,
  notReported,
  rankCensored = 0,
}: {
  reported: number;
  zero: number;
  notReported: number;
  rankCensored?: number;
}) {
  const total = Math.max(reported + zero + notReported + rankCensored, 1);
  return (
    <div>
      <div className="chip-quality-bar">
        <div style={{ width: `${(reported / total) * 100}%`, background: '#2166ac' }} title={`Reported: ${reported}`} />
        <div style={{ width: `${(zero / total) * 100}%`, background: '#d8dee6' }} title={`Zero: ${zero}`} />
        <div
          style={{
            width: `${(rankCensored / total) * 100}%`,
            background: 'repeating-linear-gradient(45deg, #c98a1f 0 2px, #ffffff 2px 4px)',
          }}
          title={`Rank-censored: ${rankCensored}`}
        />
        <div
          style={{
            width: `${(notReported / total) * 100}%`,
            background: 'repeating-linear-gradient(45deg, #9aa5b1 0 3px, #ffffff 3px 6px)',
          }}
          title={`Not reported: ${notReported}`}
        />
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.7rem', marginTop: '0.25rem', flexWrap: 'wrap', gap: '0.5rem' }}>
        <span>Reported: {reported}</span>
        <span>Zero: {zero}</span>
        {rankCensored > 0 && <span>Rank-censored: {rankCensored}</span>}
        <span>NR: {notReported}</span>
      </div>
    </div>
  );
}
