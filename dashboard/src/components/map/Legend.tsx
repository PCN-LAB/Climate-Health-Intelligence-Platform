import type { ReactNode } from 'react';
import {
  NO_DATA_COLOR,
  NO_POPULATION_COLOR,
  NOT_REPORTED_COLOR,
  RANK_CENSORED_COLOR,
  SEQUENTIAL_RAMP,
  ZERO_COLOR,
  formatScaleValue,
  type ScaleMode,
} from '../../utils/color';
import { Tooltip } from '../ui';
import { cn } from '../ui/cn';

interface Props {
  categoryLabel: string;
  scaleMode: ScaleMode;
  maxValue: number;
  className?: string;
}

/**
 * Explains all four missing-data states IN WORDS, not just swatches (spec
 * §1.7/§2.1) — colour alone never carries the "reported vs. missing"
 * distinction here. The ramp swatch also carries real numeric endpoints
 * rather than an unlabelled gradient, since a 50+ audience reading this
 * needs to know what "dark" means, not just that it's darker.
 *
 * Kept to ONE row: the base label for each state is a short, complete
 * sentence (spec's "in words" requirement is satisfied by that alone); the
 * one state whose full nuance doesn't fit in a phrase (rank-censored) gets
 * its extended explanation in a focus/hover Tooltip rather than always-on
 * wrapped text, so the legend doesn't compete with the map for the scarce
 * vertical space at 1360×768 (spec §1.9).
 */
export default function Legend({ categoryLabel, scaleMode, maxValue, className }: Props) {
  const gradient = `linear-gradient(to right, ${SEQUENTIAL_RAMP.join(', ')})`;
  const unit = scaleMode === 'share' ? '% of week total' : scaleMode === 'rate' ? 'cases per 100k population' : 'cases';

  return (
    <div className={cn('flex flex-wrap items-center gap-x-5 gap-y-1.5', className)} aria-label="Map legend">
      <div className="flex min-w-[160px] items-center gap-2">
        <span className="text-small font-bold uppercase tracking-[0.06em] text-muted">
          {categoryLabel || 'Category'} ({unit})
        </span>
        <div className="h-3 w-24 flex-none rounded-sm" style={{ background: gradient }} />
        <span className="text-small text-ink-muted">
          0–{formatScaleValue(scaleMode, maxValue)}
          {scaleMode === 'count' ? '+' : ''}
        </span>
      </div>

      <LegendItem
        swatch={
          <span
            className="h-3.5 w-3.5 rounded-sm border border-border/40 shadow-sm"
            style={{ background: ZERO_COLOR }}
          />
        }
      >
        <strong className="font-semibold text-ink-2">Zero</strong> — confirmed 0 cases (data present)
      </LegendItem>

      <LegendItem
        swatch={
          <span
            className="h-3 w-3 rounded-sm"
            style={{ background: `repeating-linear-gradient(45deg, ${NOT_REPORTED_COLOR} 0 3px, #ffffff 3px 6px)` }}
          />
        }
      >
        <strong className="font-semibold text-ink-2">Not reported</strong> — no data this week
      </LegendItem>

      <Tooltip
        placement="bottom"
        content={
          <>
            The district reported, but this category didn&apos;t rank into that week&apos;s top-10 table; the
            true value is unknown but bounded (shown on hover/select). Never treat this as zero — 91% of
            dengue district-weeks are in this state.
          </>
        }
      >
        <button type="button" className="rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus">
          <LegendItem
            swatch={
              <span
                className="h-3 w-3 rounded-sm"
                style={{
                  background: `repeating-linear-gradient(45deg, ${RANK_CENSORED_COLOR} 0 2px, #ffffff 2px 4px), repeating-linear-gradient(-45deg, ${RANK_CENSORED_COLOR} 0 2px, transparent 2px 4px)`,
                }}
              />
            }
          >
            <strong className="font-semibold text-ink-2">Rank-censored</strong> — reported, outside top-10{' '}
            <span className="underline decoration-dotted underline-offset-2">(details)</span>
          </LegendItem>
        </button>
      </Tooltip>

      {scaleMode === 'rate' && (
        <LegendItem
          swatch={
            <span
              className="h-3 w-3 rounded-sm"
              style={{
                background: `radial-gradient(circle at 25% 25%, ${NO_POPULATION_COLOR} 25%, transparent 26%), radial-gradient(circle at 75% 75%, ${NO_POPULATION_COLOR} 25%, transparent 26%), rgba(91,122,153,0.2)`,
              }}
            />
          }
        >
          <strong className="font-semibold text-ink-2">No population data</strong> — reported, rate not computable
        </LegendItem>
      )}

      <LegendItem swatch={<span className="h-3 w-3 rounded-sm border border-border/20" style={{ background: NO_DATA_COLOR }} />}>
        <strong className="font-semibold text-ink-2">No data</strong> — no polygon match, or outside this source's jurisdiction
      </LegendItem>
    </div>
  );
}

function LegendItem({ swatch, children }: { swatch: ReactNode; children: ReactNode }) {
  return (
    <div className="flex items-center gap-1.5 whitespace-nowrap text-small text-ink-muted">
      <span className="flex-none">{swatch}</span>
      <span>{children}</span>
    </div>
  );
}
