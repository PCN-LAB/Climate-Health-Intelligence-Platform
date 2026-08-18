import { forwardRef, type ButtonHTMLAttributes } from 'react';
import { cn } from './cn';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';
export type ButtonSize = 'sm' | 'md';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}

const variantClass: Record<ButtonVariant, string> = {
  // accent-ink (not accent) as the fill: it's the token verified >=7:1 for
  // white text, see src/theme/contrast-pairs.mjs.
  primary: 'bg-accent-ink text-white hover:bg-accent-deep',
  secondary: 'border border-border/25 bg-surface text-ink-2 hover:bg-surface-sunk',
  ghost: 'text-ink-2 hover:bg-surface-sunk',
  danger: 'bg-risk-high text-white hover:brightness-90',
};

const sizeClass: Record<ButtonSize, string> = {
  sm: 'h-8 px-3 text-small',
  md: 'h-control px-4 text-body',
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'secondary', size = 'md', loading = false, disabled, className, children, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded font-semibold',
        'transition-colors duration-DEFAULT ease-DEFAULT',
        'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
        'disabled:cursor-not-allowed disabled:opacity-50',
        variantClass[variant],
        sizeClass[size],
        className,
      )}
      {...rest}
    >
      {loading && (
        <span
          aria-hidden="true"
          className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"
        />
      )}
      {children}
    </button>
  );
});
