import { useEffect, useState } from 'react';
import type { RiskScanDiseaseItem } from '../../api/types';
import { Card, Pill, Select, type PillTone } from '../ui';
import { formatEpiWeekLabel } from '../../utils/epiweek';
import { useRiskScan } from './api';

const DISEASE_LABEL: Record<string, string> = {
  dengue: 'Dengue',
  malaria: 'Malaria',
  cholera: 'Cholera (AWD proxy)',
  ari: 'ARI (ALRI <5yrs proxy)',
};

/** Tone by relative-risk ratio: >1.2 = elevated, <0.8 = below-normal, else
 * neutral. `null` ratio (no reference available at all) always gets its own
 * neutral/unknown tone — never coerced into "normal" just because there's
 * no data to compare against. */
function riskTone(ratio: number | null): PillTone {
  if (ratio === null) return 'neutral';
  if (ratio >= 1.2) return 'high';
  if (ratio <= 0.8) return 'low';
  return 'med';
}

function fmt(n: number | null | undefined, digits = 1): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—';
  return n.toLocaleString(undefined, { maximumFractionDigits: digits });
}

function DiseaseRiskCard({ item }: { item: RiskScanDiseaseItem }) {
  const tone = riskTone(item.relative_risk_ratio);
  const hasBaseline = item.l1_baseline.n_years > 0 && item.l1_baseline.mean !== null;
  return (
    <Card density="compact" className="gap-2">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-small font-black uppercase tracking-[0.08em] text-muted">
            #{item.risk_rank} · {DISEASE_LABEL[item.disease] ?? item.disease}
          </p>
          <p className="text-h3 text-ink">{fmt(item.l2_predicted_mean)} predicted cases</p>
        </div>
        <Pill tone={tone}>
          {item.relative_risk_ratio === null ? 'No reference' : `${fmt(item.relative_risk_ratio, 2)}× typical`}
        </Pill>
      </div>
      <div className="rounded bg-surface-sunk px-3 py-2 text-small text-ink-muted">
        <span className="font-bold uppercase tracking-[0.06em] text-muted">L1 baseline (seasonal-naive): </span>
        {hasBaseline ? (
          <>
            {fmt(item.l1_baseline.mean)} ± {fmt(item.l1_baseline.std)} ({item.l1_baseline.n_years}{' '}
            {item.l1_baseline.n_years === 1 ? 'year' : 'years'} of same-week history)
          </>
        ) : (
          'No reported/zero history for this district at this epi-week — cannot compute a baseline.'
        )}
      </div>
      {item.risk_reference_source && (
        <p className="text-small text-muted">
          Risk ratio reference:{' '}
          {item.risk_reference_source === 'district_seasonal_history'
            ? "this district's own seasonal-naive history"
            : "this disease's typical level (overall validated mean), since no district-specific history exists"}
          .
        </p>
      )}
    </Card>
  );
}

export default function RiskScanPanel() {
  const [district, setDistrict] = useState<string | undefined>(undefined);
  const [epiweek, setEpiweek] = useState<string | undefined>(undefined);
  const riskScanQ = useRiskScan(district, epiweek);

  // Once the backend resolves its defaults, reflect them in the pickers so
  // the controls never sit empty/inconsistent with what's actually shown.
  useEffect(() => {
    if (!riskScanQ.data) return;
    if (!district) setDistrict(riskScanQ.data.district.pcode);
    if (!epiweek) setEpiweek(riskScanQ.data.epiweek);
  }, [riskScanQ.data, district, epiweek]);

  const districtOptions = (riskScanQ.data?.available_districts ?? []).map((d) => ({
    value: d.pcode,
    label: `${d.district} (${d.province})`,
  }));
  const epiweekOptions = (riskScanQ.data?.available_epiweeks ?? []).map((w) => ({
    value: w,
    label: formatEpiWeekLabel(w),
  }));

  return (
    <Card density="comfortable">
      <Card.Header>
        <div>
          <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">Risk scan</p>
          <h2 className="text-h2 text-ink">Which diseases are at risk in this district, this week?</h2>
          <p className="text-small text-ink-muted">
            All 4 forecast models evaluated at once, ranked by how elevated each is vs. its own typical level —
            never just the headline model's number, the seasonal-naive baseline is always shown alongside.
          </p>
        </div>
      </Card.Header>
      <Card.Body>
        <div className="mb-4 flex flex-wrap items-end gap-4">
          <Select
            label="District"
            value={district ?? ''}
            onChange={(e) => setDistrict(e.target.value)}
            className="min-w-[16rem]"
            options={districtOptions}
            disabled={districtOptions.length === 0}
          />
          <Select
            label="Epi-week"
            value={epiweek ?? ''}
            onChange={(e) => setEpiweek(e.target.value)}
            className="min-w-[10rem]"
            options={epiweekOptions}
            disabled={epiweekOptions.length === 0}
          />
        </div>

        {riskScanQ.isLoading && <p className="text-body text-ink-muted">Loading…</p>}
        {riskScanQ.isError && (
          <p className="text-body text-risk-high">
            Failed to load: {String((riskScanQ.error as Error)?.message ?? riskScanQ.error)}
          </p>
        )}
        {riskScanQ.data && (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {riskScanQ.data.diseases.map((item) => (
              <DiseaseRiskCard key={item.disease} item={item} />
            ))}
          </div>
        )}
      </Card.Body>
    </Card>
  );
}
