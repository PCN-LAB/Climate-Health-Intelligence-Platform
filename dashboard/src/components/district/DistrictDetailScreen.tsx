import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Dropdown, InlineLoading, InlineNotification, Loading, Tag, Tile } from '@carbon/react';
import { ArrowLeft } from '@carbon/icons-react';
import { useDistrict, useMeta, useTimeseries } from '../../api/queries';
import EpiClimateChart from './EpiClimateChart';
import { QualityBar } from './DistrictPanel';
import { formatEpiWeekLabel } from '../../utils/epiweek';

export default function DistrictDetailScreen() {
  const { pcode } = useParams<{ pcode: string }>();
  const metaQ = useMeta();
  const districtQ = useDistrict(pcode);
  const [category, setCategory] = useState<string | undefined>();

  useEffect(() => {
    if (!category && metaQ.data?.categories.length) setCategory(metaQ.data.categories[0].id);
  }, [metaQ.data, category]);

  const seriesQ = useTimeseries(pcode, category);
  const categoryLabel = metaQ.data?.categories.find((c) => c.id === category)?.label ?? '';

  if (!pcode) return <InlineNotification kind="error" title="No district specified" lowContrast />;
  if (districtQ.isLoading || metaQ.isLoading) return <Loading description="Loading district…" withOverlay={false} />;
  if (districtQ.isError) {
    return (
      <div className="chip-page-body">
        <InlineNotification kind="error" title="District not found" subtitle={String(districtQ.error)} lowContrast />
      </div>
    );
  }
  const d = districtQ.data!;

  return (
    <div>
      <div className="chip-page-header">
        <Link to="/map" style={{ display: 'inline-flex', alignItems: 'center', gap: '0.25rem' }}>
          <ArrowLeft size={16} /> Back to map
        </Link>
        <h2 style={{ marginTop: '0.5rem' }}>
          {d.district} <span style={{ color: 'var(--cds-text-secondary)', fontWeight: 400 }}>· {d.province}</span>
        </h2>
        <p style={{ color: 'var(--cds-text-secondary)' }}>
          Latest data: {formatEpiWeekLabel(d.latest_epiweek)} · pcode {d.pcode}
        </p>
        <Dropdown
          id="district-category"
          titleText="Disease / syndrome"
          label="Select category"
          items={metaQ.data?.categories ?? []}
          itemToString={(item) => item?.label ?? ''}
          selectedItem={metaQ.data?.categories.find((c) => c.id === category) ?? null}
          onChange={({ selectedItem }) => selectedItem && setCategory(selectedItem.id)}
          size="sm"
          style={{ maxWidth: '18rem' }}
        />
      </div>

      <div className="chip-page-body">
        <div className="chip-overview-grid">
          <Tile>
            <h4 style={{ marginBottom: '0.5rem' }}>Epi curve vs. precipitation</h4>
            {seriesQ.data ? (
              <EpiClimateChart points={seriesQ.data.points} categoryLabel={categoryLabel} />
            ) : (
              <InlineLoading description="Loading time series…" />
            )}
          </Tile>

          <Tile>
            <h4 style={{ marginBottom: '0.5rem' }}>Category breakdown, latest week</h4>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
              {d.categories.map((c) => (
                <Tag key={c.id} type={c.value_status === 'not_reported' ? 'gray' : 'blue'}>
                  {c.label}: {c.value_status === 'not_reported' ? 'NR' : (c.value ?? 0)}
                </Tag>
              ))}
            </div>

            <h4 style={{ margin: '1.5rem 0 0.5rem' }}>Data quality (last 30 weeks, all categories)</h4>
            <QualityBar reported={d.quality.reported} zero={d.quality.zero} notReported={d.quality.not_reported} />
          </Tile>
        </div>
      </div>
    </div>
  );
}
