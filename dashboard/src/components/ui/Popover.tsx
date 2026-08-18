import {
  useEffect,
  useId,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from 'react';
import { cn } from './cn';

export type PopoverAlign = 'start' | 'end';

interface PopoverProps {
  /** Render prop so the trigger can reflect open state (aria-expanded etc). */
  renderTrigger: (props: {
    'aria-expanded': boolean;
    'aria-haspopup': 'dialog';
    'aria-controls': string;
    onClick: () => void;
    ref: RefObject<HTMLButtonElement>;
  }) => ReactNode;
  children: ReactNode;
  align?: PopoverAlign;
  className?: string;
}

/**
 * Click-to-open panel anchored to its trigger. Closes on outside click and
 * Escape (focus returns to the trigger), which is the behaviour the
 * Knowledge Graph card and the date-range control both need. Not a full
 * focus trap — the panel's contents are expected to be a short form or
 * list, not a modal task; use Modal for anything that needs one.
 */
export function Popover({ renderTrigger, children, align = 'start', className }: PopoverProps) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;

    function onPointerDown(e: MouseEvent) {
      const target = e.target as Node;
      if (panelRef.current?.contains(target) || triggerRef.current?.contains(target)) return;
      setOpen(false);
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        setOpen(false);
        triggerRef.current?.focus();
      }
    }
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  return (
    <div className="relative inline-block">
      {renderTrigger({
        'aria-expanded': open,
        'aria-haspopup': 'dialog',
        'aria-controls': panelId,
        onClick: () => setOpen((o) => !o),
        ref: triggerRef,
      })}
      {open && (
        <div
          ref={panelRef}
          id={panelId}
          role="dialog"
          aria-modal="false"
          className={cn(
            'absolute z-50 mt-1.5 min-w-[220px] max-h-80 overflow-y-auto rounded border border-border/10',
            'bg-surface p-2 shadow-lg',
            align === 'start' ? 'left-0' : 'right-0',
            className,
          )}
        >
          {children}
        </div>
      )}
    </div>
  );
}
