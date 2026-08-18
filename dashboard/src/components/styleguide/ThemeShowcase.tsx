import { useState } from 'react';
import type { DesignTheme } from '../../theme/ThemeProvider';
import { Button, Card, Modal, Pill, Popover, Select, SegmentedControl, Skeleton, Stat, Switch, Tooltip } from '../ui';

const SWATCHES: Array<{ label: string; className: string; textClassName?: string }> = [
  { label: 'bg', className: 'bg-bg' },
  { label: 'surface', className: 'bg-surface border border-border/15' },
  { label: 'surface-sunk', className: 'bg-surface-sunk' },
  { label: 'surface-alt', className: 'bg-surface-alt' },
  { label: 'surface-navy', className: 'bg-surface-navy', textClassName: 'text-on-navy' },
  { label: 'accent', className: 'bg-accent' },
  { label: 'accent-ink', className: 'bg-accent-ink', textClassName: 'text-white' },
  { label: 'accent-wash', className: 'bg-accent-wash' },
  { label: 'risk-high', className: 'bg-risk-high', textClassName: 'text-white' },
  { label: 'risk-med', className: 'bg-risk-med', textClassName: 'text-white' },
  { label: 'risk-low', className: 'bg-risk-low', textClassName: 'text-white' },
];

const INK_SCALE = [
  { label: 'ink', className: 'text-ink' },
  { label: 'ink-2', className: 'text-ink-2' },
  { label: 'ink-muted (AAA body)', className: 'text-ink-muted' },
  { label: 'muted (12px metadata)', className: 'text-muted text-small' },
];

/**
 * Full gallery for ONE theme, wrapped in its own `data-theme` attribute so
 * carbon and fluent can render side by side regardless of which theme is
 * active app-wide (CSS custom properties cascade normally from this div).
 */
export function ThemeShowcase({ theme }: { theme: DesignTheme }) {
  const [segment, setSegment] = useState<'week' | 'month' | 'year'>('month');
  const [switchOn, setSwitchOn] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);

  return (
    <div data-theme={theme} data-chip-root className="flex flex-col gap-gutter rounded-lg bg-bg p-gutter">
      <div className="flex items-baseline justify-between">
        <h2 className="text-h1 capitalize text-ink">{theme}</h2>
        <span className="text-small font-bold uppercase tracking-[0.08em] text-muted">
          radius {getComputedRadiusLabel(theme)} · data-theme=&quot;{theme}&quot;
        </span>
      </div>

      {/* ---- Colour swatches ---- */}
      <Card density="compact">
        <Card.Header density="compact">
          <h3 className="text-h3 text-ink">Colour tokens</h3>
        </Card.Header>
        <Card.Body density="compact" className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {SWATCHES.map((s) => (
            <div key={s.label} className={`flex h-16 flex-col justify-between rounded p-2 ${s.className}`}>
              <span className={`text-small font-bold ${s.textClassName ?? 'text-ink'}`}>{s.label}</span>
            </div>
          ))}
        </Card.Body>
      </Card>

      {/* ---- Type ramp ---- */}
      <Card density="compact">
        <Card.Header density="compact">
          <h3 className="text-h3 text-ink">Type ramp</h3>
        </Card.Header>
        <Card.Body density="compact" className="flex flex-col gap-2">
          <p className="text-display text-ink">Display 28</p>
          <p className="text-h1 text-ink">Heading 1 — 24px</p>
          <p className="text-h2 text-ink">Heading 2 — 18px</p>
          <p className="text-h3 text-ink">Heading 3 — 15px</p>
          <p className="text-body text-ink">Body 14px — minimum size for anything a user must read.</p>
          <p className="text-small text-muted">Small 12px — non-essential metadata only, e.g. timestamps.</p>
        </Card.Body>
      </Card>

      {/* ---- Ink scale ---- */}
      <Card density="compact">
        <Card.Header density="compact">
          <h3 className="text-h3 text-ink">Ink scale (on surface)</h3>
        </Card.Header>
        <Card.Body density="compact" className="flex flex-col gap-1.5">
          {INK_SCALE.map((i) => (
            <p key={i.label} className={`text-body font-semibold ${i.className}`}>
              {i.label} — the quick brown fox
            </p>
          ))}
        </Card.Body>
      </Card>

      {/* ---- Risk pills ---- */}
      <Card density="compact">
        <Card.Header density="compact">
          <h3 className="text-h3 text-ink">Pills (colour + glyph, never colour alone)</h3>
        </Card.Header>
        <Card.Body density="compact" className="flex flex-wrap gap-2">
          <Pill tone="high">High risk</Pill>
          <Pill tone="med">Medium risk</Pill>
          <Pill tone="low">Low risk</Pill>
          <Pill tone="info">Info</Pill>
          <Pill tone="neutral">No data</Pill>
        </Card.Body>
      </Card>

      {/* ---- Stat tiles ---- */}
      <Card density="compact">
        <Card.Header density="compact">
          <h3 className="text-h3 text-ink">Stat / KPI tile</h3>
        </Card.Header>
        <Card.Body density="compact" className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          <Stat label="Suspected cases" value="1,284" delta="+6.2%" tone="up-bad" baseline="vs 4-wk avg" />
          <Stat label="Districts flagged" value="18" unit="/ 156" delta="-2" tone="down-good" baseline="vs last week" />
          <Stat label="Data completeness" value="92" unit="%" tone="neutral" baseline="epi-week 33" />
        </Card.Body>
      </Card>

      {/* ---- Buttons / controls ---- */}
      <Card density="compact">
        <Card.Header density="compact">
          <h3 className="text-h3 text-ink">Buttons &amp; controls</h3>
        </Card.Header>
        <Card.Body density="compact" className="flex flex-wrap items-center gap-3">
          <Button variant="primary">Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="danger">Danger</Button>
          <Button variant="primary" loading>
            Loading
          </Button>
          <Button variant="secondary" disabled>
            Disabled
          </Button>
          <SegmentedControl
            aria-label="Time range"
            value={segment}
            onChange={setSegment}
            options={[
              { value: 'week', label: 'Week' },
              { value: 'month', label: 'Month' },
              { value: 'year', label: 'Year' },
            ]}
          />
          <Switch checked={switchOn} onChange={setSwitchOn} label="Auto-refresh" />
        </Card.Body>
      </Card>

      {/* ---- Select / Tooltip / Popover / Modal ---- */}
      <Card density="compact">
        <Card.Header density="compact">
          <h3 className="text-h3 text-ink">Select, Tooltip, Popover, Modal</h3>
        </Card.Header>
        <Card.Body density="compact" className="flex flex-wrap items-end gap-4">
          <Select
            label="Province"
            options={[
              { value: 'sindh', label: 'Sindh' },
              { value: 'punjab', label: 'Punjab' },
              { value: 'kp', label: 'Khyber Pakhtunkhwa' },
            ]}
          />
          <Tooltip content="SPI-3: 3-month Standardized Precipitation Index.">
            <button
              type="button"
              className="h-control rounded border border-border/20 bg-surface px-3 text-body font-semibold text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
            >
              Hover for tooltip
            </button>
          </Tooltip>
          <Popover
            renderTrigger={(props) => (
              <button
                {...props}
                type="button"
                className="h-control rounded border border-border/20 bg-surface px-3 text-body font-semibold text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
              >
                Open popover
              </button>
            )}
          >
            <p className="px-2 py-1 text-body text-ink-2">Date range, filters, or a graph legend go here.</p>
          </Popover>
          <Button variant="secondary" onClick={() => setModalOpen(true)}>
            Open modal
          </Button>
        </Card.Body>
      </Card>

      {/* ---- Skeleton / navy card ---- */}
      <div className="grid grid-cols-1 gap-card-gap sm:grid-cols-2">
        <Card density="compact">
          <Card.Header density="compact">
            <h3 className="text-h3 text-ink">Skeleton</h3>
          </Card.Header>
          <Card.Body density="compact" className="flex flex-col gap-2">
            <Skeleton className="h-4 w-2/3" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-20 w-full" />
          </Card.Body>
        </Card>
        <Card density="compact" tone="navy">
          <Card.Header density="compact">
            <h3 className="text-h3 text-on-navy">Navy highlight card</h3>
          </Card.Header>
          <Card.Body density="compact">
            <p className="text-body text-on-navy">One dark surface reserved for a single hero per screen.</p>
            <p className="mt-1 text-small text-on-navy-muted">on-navy-muted secondary text</p>
          </Card.Body>
        </Card>
      </div>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Example modal" footer={<Button variant="primary" onClick={() => setModalOpen(false)}>Done</Button>}>
        <p className="text-body text-ink-2">
          Native &lt;dialog&gt; under the hood — focus trap, Esc-to-close and page inertness come from the platform.
        </p>
      </Modal>
    </div>
  );
}

function getComputedRadiusLabel(theme: DesignTheme) {
  return theme === 'carbon' ? '2px' : '8px';
}
