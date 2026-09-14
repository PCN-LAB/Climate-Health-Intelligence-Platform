import { useState } from 'react';
import { SegmentedControl } from '../ui';
import SyntheticOnlyBanner from './SyntheticOnlyBanner';
import RiskScanPanel from './RiskScanPanel';
import DiseaseForecastPanel from './DiseaseForecastPanel';
import ValidationPanel from './ValidationPanel';

type Section = 'risk-scan' | 'disease' | 'validation';

/**
 * Forecast screen (route /forecast) — serves off the L1/L2 artifacts in
 * pipeline/forecast/models/ via /api/forecast/* (see API-CONTRACT.md's
 * "Forecast endpoints" section and backend/app/modules/forecast/).
 *
 * Deliberately does NOT read/thread DataModeContext for its own data calls
 * (see components/forecast/api.ts and SyntheticOnlyBanner.tsx) — this
 * screen still renders inside the same AppShell/nav/global mode banner as
 * every other screen, but its own fetches never vary with that toggle,
 * because every model here is synthetic-only right now. The banner below
 * is this screen's own persistent, independent statement of that fact.
 */
export default function ForecastScreen() {
  const [section, setSection] = useState<Section>('risk-scan');

  return (
    <div className="flex flex-col gap-card-gap p-gutter">
      <SyntheticOnlyBanner />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-body text-ink-muted">
            Climate-driven disease risk, from the credibility-ladder models in{' '}
            <code className="rounded bg-surface-sunk px-1 py-0.5 text-small">pipeline/forecast/</code>.
          </p>
        </div>
        <SegmentedControl
          aria-label="Forecast section"
          value={section}
          onChange={setSection}
          options={[
            { value: 'risk-scan', label: 'Risk scan' },
            { value: 'disease', label: 'Disease drilldown' },
            { value: 'validation', label: 'Methodology validation' },
          ]}
        />
      </div>

      {section === 'risk-scan' && <RiskScanPanel />}
      {section === 'disease' && <DiseaseForecastPanel />}
      {section === 'validation' && <ValidationPanel />}
    </div>
  );
}
