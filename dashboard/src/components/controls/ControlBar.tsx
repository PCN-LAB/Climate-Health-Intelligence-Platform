import type { Category, ProvinceRef, QualityResponse } from '../../api/types';
import { Popover, Select, SegmentedControl } from '../ui';
import { cn } from '../ui/cn';
import { DateRangePopover, type DateRangeValue } from './DateRangePopover';
import type { ViewMode } from './types';

// Named per the /api/quality "sources" note (NIH/DHIS/PITB-DSS/AJK/Punjab
// Health Week panel) — see docs there. No endpoint accepts a source filter
// parameter, so this cluster is deliberately informational, not a working
// filter: showing a fake "filter" that silently did nothing would violate
// the platform's own correctness rules (spec §2) just as much as a fake
// data value would.
const ACTIVE_SOURCES = ['NIH', 'DHIS', 'PITB-DSS', 'AJK', 'Punjab Health Week'];

interface ClusterProps {
  label: string;
  className?: string;
  children: React.ReactNode;
}

function Cluster({ label, className, children }: ClusterProps) {
  return (
    <div className={cn('flex flex-col gap-1.5', className)}>
      <span className="text-small font-bold uppercase tracking-[0.08em] text-muted">{label}</span>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  );
}

function Divider() {
  return <div className="hidden self-stretch border-l border-border/10 md:block" aria-hidden="true" />;
}

interface ControlBarProps {
  mode: ViewMode;
  onModeChange: (mode: ViewMode) => void;
  categories: Category[];
  category: string;
  onCategoryChange: (id: string) => void;
  provinces: ProvinceRef[];
  region: string | null;
  onRegionChange: (pcode: string | null) => void;
  years: number[];
  dateRange: DateRangeValue;
  onDateRangeApply: (v: DateRangeValue) => void;
  quality?: QualityResponse;
}

/**
 * The control bar, grouped into three labelled clusters with visible
 * separation (spec §1.3) rather than the reference's flat run of pills:
 * (a) view mode, (b) filters (diseases / region / sources), (c) time —
 * the new date popup, replacing the year-select + month-range-slider row.
 */
export function ControlBar({
  mode,
  onModeChange,
  categories,
  category,
  onCategoryChange,
  provinces,
  region,
  onRegionChange,
  years,
  dateRange,
  onDateRangeApply,
  quality,
}: ControlBarProps) {
  const regionLabel = region ? (provinces.find((p) => p.pcode === region)?.name ?? region) : 'All regions';

  return (
    <div className="flex flex-wrap items-start gap-4 rounded-lg border border-border/10 bg-surface p-3 shadow-sm md:gap-5">
      <Cluster label="View mode">
        <SegmentedControl
          aria-label="Analysis direction"
          value={mode}
          onChange={onModeChange}
          options={[
            { value: 'disease', label: 'Disease-first' },
            { value: 'climate', label: 'Climate-first' },
          ]}
        />
      </Cluster>

      <Divider />

      <Cluster label="Filters" className="min-w-0 flex-1">
        <Select
          label="Diseases"
          hideLabel
          value={category}
          onChange={(e) => onCategoryChange(e.target.value)}
          className="min-w-[13rem] max-w-[16rem]"
          options={categories.map((c) => ({ value: c.id, label: c.label }))}
        />

        <Select
          label="Region"
          hideLabel
          value={region ?? '__all__'}
          onChange={(e) => onRegionChange(e.target.value === '__all__' ? null : e.target.value)}
          className="min-w-[10rem]"
          options={[{ value: '__all__', label: 'All regions' }, ...provinces.map((p) => ({ value: p.pcode, label: p.name }))]}
        />
        <span className="sr-only" aria-live="polite">
          {regionLabel}
        </span>

        <Popover
          renderTrigger={(triggerProps) => (
            <button
              type="button"
              {...triggerProps}
              className={cn(
                'flex h-control items-center gap-2 rounded border border-border/20 bg-surface px-3',
                'text-body font-semibold text-ink-2 hover:bg-surface-sunk',
                'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
              )}
            >
              Sources
              <span className="text-small font-normal text-muted">{ACTIVE_SOURCES.length} active</span>
            </button>
          )}
        >
          <div className="flex w-72 flex-col gap-2 p-2">
            <p className="text-small font-bold uppercase tracking-[0.08em] text-muted">
              Data sources (always included)
            </p>
            <ul className="flex flex-wrap gap-1.5">
              {ACTIVE_SOURCES.map((s) => (
                <li key={s} className="rounded-pill bg-surface-sunk px-2 py-0.5 text-small font-semibold text-ink-2">
                  {s}
                </li>
              ))}
            </ul>
            <p className="text-small text-ink-muted">
              {quality
                ? `${quality.rows_total.toLocaleString()} rows ingested across all sources — ${(quality.rows_by_value_status.reported ?? 0).toLocaleString()} reported, ${(quality.rows_by_value_status.zero ?? 0).toLocaleString()} zero, ${(quality.rows_by_value_status.not_reported ?? 0).toLocaleString()} not reported.`
                : 'Loading data-quality summary…'}
            </p>
            <p className="text-small text-ink-muted">
              Every total on this screen already includes all active sources — source-level filtering isn&apos;t
              available in this API yet.
            </p>
          </div>
        </Popover>
      </Cluster>

      <Divider />

      <Cluster label="Time">
        <DateRangePopover years={years} value={dateRange} onApply={onDateRangeApply} />
      </Cluster>
    </div>
  );
}
