import type { ReactNode } from 'react';
import { cn } from './cn';

export type PillTone = 'high' | 'med' | 'low' | 'info' | 'neutral';

const toneClass: Record<PillTone, string> = {
  high: 'bg-risk-high-wash text-risk-high',
  med: 'bg-risk-med-wash text-risk-med',
  low: 'bg-risk-low-wash text-risk-low',
  info: 'bg-accent-wash text-accent-ink',
  neutral: 'bg-surface-sunk text-ink-muted',
};

// Never colour alone: every tone gets its own glyph so meaning survives
// greyscale printing and colour-blindness — mirrors chip-pill in the
// reference (chip-ui.css).
const toneGlyph: Record<PillTone, string> = {
  high: '▲',
  med: '◆',
  low: '●',
  info: 'ⓘ',
  neutral: '–',
};

interface PillProps {
  tone: PillTone;
  children: ReactNode;
  className?: string;
  title?: string;
}

export function Pill({ tone, children, className, title }: PillProps) {
  return (
    <span
      title={title}
      className={cn(
        'inline-flex items-center gap-1.5 whitespace-nowrap rounded-pill px-2.5 py-0.5',
        'text-small font-bold tracking-[0.02em]',
        toneClass[tone],
        className,
      )}
    >
      <span aria-hidden="true" className="text-[9px] leading-none">
        {toneGlyph[tone]}
      </span>
      {children}
    </span>
  );
}
