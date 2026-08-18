import type { ReactNode } from 'react';
import { cn } from './cn';

export type StatTone = 'neutral' | 'up-bad' | 'up-good' | 'down-bad' | 'down-good';

interface StatProps {
  label: string;
  value: ReactNode;
  unit?: string;
  /** Short "vs baseline" note — kept to `small` size, non-essential detail. */
  baseline?: string;
  delta?: string;
  tone?: StatTone;
  className?: string;
}

const toneClass: Record<StatTone, string> = {
  neutral: 'text-ink-muted',
  'up-bad': 'text-risk-high',
  'down-bad': 'text-risk-high',
  'up-good': 'text-risk-low',
  'down-good': 'text-risk-low',
};

const toneGlyph: Record<StatTone, string> = {
  neutral: '•', // never colour alone — pair every delta with a glyph
  'up-bad': '▲',
  'down-bad': '▼',
  'up-good': '▲',
  'down-good': '▼',
};

/** KPI tile. Every value answers "is this normal?" via baseline/delta, not just "what is it?" */
export function Stat({ label, value, unit, baseline, delta, tone = 'neutral', className }: StatProps) {
  return (
    <div className={cn('relative overflow-hidden rounded-md border border-border/10 bg-surface p-4 shadow-sm', className)}>
      <p className="text-small font-bold uppercase tracking-[0.08em] text-muted">{label}</p>
      <p className="mt-2 text-display leading-none tracking-tight text-ink">
        {value}
        {unit ? <span className="ml-1 text-h3 font-semibold text-ink-muted">{unit}</span> : null}
      </p>
      {(delta || baseline) && (
        <p className={cn('mt-2 flex items-center gap-1 text-small font-semibold', toneClass[tone])}>
          {delta ? (
            <span aria-hidden="true" className="text-[9px]">
              {toneGlyph[tone]}
            </span>
          ) : null}
          {delta}
          {baseline ? <span className="font-normal text-muted">&nbsp;{baseline}</span> : null}
        </p>
      )}
    </div>
  );
}
