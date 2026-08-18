import { cn } from './cn';

interface SkeletonProps {
  className?: string;
  /** Accessible label announced while the real content loads. */
  label?: string;
}

/** Loading placeholder. Respects prefers-reduced-motion via the shimmer keyframe in tailwind.css. */
export function Skeleton({ className, label = 'Loading' }: SkeletonProps) {
  return (
    <span
      role="status"
      aria-label={label}
      className={cn('chip-skeleton block rounded-sm', className)}
    />
  );
}
