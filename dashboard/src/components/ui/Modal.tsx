import { useEffect, useRef, type ReactNode } from 'react';
import { cn } from './cn';

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
}

/**
 * Native <dialog> — focus trapping, Esc-to-close and inertness of the page
 * behind all come from the platform for free (mirrors .chip-modal in the
 * reference). Controlled by `open`; call onClose from both the close
 * button and the dialog's native `close` event (Esc / backdrop dismiss).
 */
export function Modal({ open, onClose, title, children, footer, className }: ModalProps) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const onCancel = (e: Event) => {
      // let Esc close natively, but keep React state in sync
      e.preventDefault();
      onClose();
    };
    const onBackdropClick = (e: MouseEvent) => {
      if (e.target === el) onClose();
    };
    el.addEventListener('cancel', onCancel);
    el.addEventListener('click', onBackdropClick);
    return () => {
      el.removeEventListener('cancel', onCancel);
      el.removeEventListener('click', onBackdropClick);
    };
  }, [onClose]);

  return (
    <dialog
      ref={ref}
      className={cn(
        'w-[min(720px,calc(100vw-2rem))] max-h-[min(640px,calc(100dvh-2rem))] overflow-hidden rounded-lg p-0',
        'border border-border/10 bg-surface text-ink shadow-lg backdrop:bg-ink/40',
        className,
      )}
      aria-labelledby="chip-modal-title"
      onClose={onClose}
    >
      <div className="grid max-h-[inherit] grid-rows-[auto_minmax(0,1fr)_auto]">
        <div className="flex items-start justify-between gap-4 border-b border-border/10 px-5 py-4">
          <h2 id="chip-modal-title" className="text-h2 text-ink">
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className={cn(
              'grid h-8 w-8 flex-none place-items-center rounded border border-border/20 text-ink-muted',
              'hover:bg-surface-sunk focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
            )}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>
        <div className="min-h-0 overflow-y-auto px-5 py-4">{children}</div>
        {footer && (
          <div className="flex items-center justify-end gap-2 border-t border-border/10 bg-surface-sunk px-5 py-3">
            {footer}
          </div>
        )}
      </div>
    </dialog>
  );
}
