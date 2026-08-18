import { forwardRef, useId, type SelectHTMLAttributes } from 'react';
import { cn } from './cn';

interface Option {
  value: string;
  label: string;
}

interface SelectProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, 'size'> {
  label: string;
  hideLabel?: boolean;
  hint?: string;
  options: Option[];
}

/** Native <select> under the hood — full keyboard/AT support for free. */
export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  { label, hideLabel = false, hint, options, id, className, ...rest },
  ref,
) {
  const autoId = useId();
  const selectId = id ?? autoId;
  const hintId = hint ? `${selectId}-hint` : undefined;

  return (
    <div className="flex flex-col gap-1">
      <label
        htmlFor={selectId}
        className={cn(
          'text-small font-bold uppercase tracking-[0.08em] text-muted',
          hideLabel && 'sr-only',
        )}
      >
        {label}
      </label>
      <select
        ref={ref}
        id={selectId}
        aria-describedby={hintId}
        className={cn(
          'h-control rounded border border-border/20 bg-surface px-3 text-body font-semibold text-ink-2',
          'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
          className,
        )}
        {...rest}
      >
        {options.map((opt) => (
          <option key={opt.value} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </select>
      {hint && (
        <span id={hintId} className="text-small text-muted">
          {hint}
        </span>
      )}
    </div>
  );
});
