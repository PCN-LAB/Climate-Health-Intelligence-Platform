import type { HTMLAttributes, ReactNode } from 'react';
import { cn } from './cn';

export type CardDensity = 'compact' | 'comfortable';
export type CardTone = 'surface' | 'navy';

const densityPad: Record<CardDensity, string> = {
  compact: 'p-3',
  comfortable: 'p-5',
};

const densityGap: Record<CardDensity, string> = {
  compact: 'gap-2',
  comfortable: 'gap-4',
};

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  density?: CardDensity;
  tone?: CardTone;
  children: ReactNode;
}

/**
 * The workhorse container. `density` controls internal padding/gap so
 * screens can go denser without hand-rolling spacing; `tone="navy"` is the
 * one dark surface in the product (see chip-card--navy in the reference) —
 * reserve it for a single hero/highlight card per screen, not everywhere.
 */
export function Card({ density = 'comfortable', tone = 'surface', className, children, ...rest }: CardProps) {
  return (
    <div
      className={cn(
        'flex flex-col rounded-lg border shadow-sm',
        densityGap[density],
        tone === 'surface' && 'border-border/10 bg-surface text-ink',
        tone === 'navy' &&
          'border-transparent bg-gradient-to-br from-surface-navy-2 to-surface-navy text-on-navy shadow-lg',
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  );
}

function CardHeader({
  density = 'comfortable',
  className,
  children,
  ...rest
}: HTMLAttributes<HTMLDivElement> & { density?: CardDensity }) {
  return (
    <div
      className={cn(
        'flex items-start justify-between gap-3 border-b border-border/10',
        densityPad[density],
        'pb-2',
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  );
}

function CardBody({
  density = 'comfortable',
  className,
  children,
  ...rest
}: HTMLAttributes<HTMLDivElement> & { density?: CardDensity }) {
  return (
    <div className={cn('flex-1', densityPad[density], className)} {...rest}>
      {children}
    </div>
  );
}

function CardFooter({
  density = 'comfortable',
  className,
  children,
  ...rest
}: HTMLAttributes<HTMLDivElement> & { density?: CardDensity }) {
  return (
    <div
      className={cn(
        'flex items-center justify-end gap-2 border-t border-border/10',
        densityPad[density],
        'pt-2',
        className,
      )}
      {...rest}
    >
      {children}
    </div>
  );
}

Card.Header = CardHeader;
Card.Body = CardBody;
Card.Footer = CardFooter;
