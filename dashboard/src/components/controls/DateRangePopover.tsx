import { useRef, useState, type KeyboardEvent } from 'react';
import { Popover, Button, Select } from '../ui';
import { cn } from '../ui/cn';
import { CalendarIcon } from '../layout/icons';

const MONTH_LABELS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export interface DateRangeValue {
  year: number;
  /** 0-11 */
  monthFrom: number;
  /** 0-11 */
  monthTo: number;
}

interface DateRangePopoverProps {
  years: number[];
  value: DateRangeValue;
  onApply: (value: DateRangeValue) => void;
}

export function formatDateRange({ year, monthFrom, monthTo }: DateRangeValue): string {
  return monthFrom === monthTo
    ? `${MONTH_LABELS[monthFrom]} ${year}`
    : `${MONTH_LABELS[monthFrom]}–${MONTH_LABELS[monthTo]} ${year}`;
}

const FOCUSABLE_SELECTOR =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/** Closes the currently-open Popover and returns focus to its trigger, by
 * reusing the SAME Escape-key path Popover already implements internally
 * (src/components/ui/Popover.tsx's own document keydown listener) — we
 * cannot edit ui/Popover.tsx (out of scope) and it doesn't expose an
 * imperative close(), so Apply/Cancel dispatch the real key event rather
 * than duplicating that logic. */
function dispatchEscape() {
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
}

function MonthGrid({
  year,
  from,
  to,
  onPick,
}: {
  year: number;
  from: number;
  to: number;
  onPick: (m: number) => void;
}) {
  return (
    <div role="group" aria-label={`Month range within ${year}`} className="grid grid-cols-4 gap-1">
      {MONTH_LABELS.map((label, m) => {
        const inRange = m >= from && m <= to;
        const isEdge = m === from || m === to;
        return (
          <button
            key={label}
            type="button"
            aria-pressed={inRange}
            onClick={() => onPick(m)}
            className={cn(
              'rounded px-2 py-1.5 text-small font-bold transition-colors duration-DEFAULT ease-DEFAULT',
              'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
              isEdge
                ? 'bg-accent-ink text-white'
                : inRange
                  ? 'bg-accent-wash text-accent-ink'
                  : 'bg-surface-sunk text-ink-2 hover:bg-surface-alt',
            )}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}

function DateRangePanel({
  years,
  committed,
  onApply,
}: {
  years: number[];
  committed: DateRangeValue;
  onApply: (v: DateRangeValue) => void;
}) {
  // Fresh local state every time this mounts — Popover only mounts its
  // children while open (see ui/Popover.tsx's `{open && ...}`), so this
  // naturally resets to the committed value on every open and discards
  // any uncommitted edits on close without extra bookkeeping. This is
  // exactly "show the pending selection while open; apply on confirm."
  const [year, setYear] = useState(committed.year);
  const [from, setFrom] = useState(committed.monthFrom);
  const [to, setTo] = useState(committed.monthTo);
  // Two-click range: first click starts a new single-month selection,
  // second click (any month) closes the range around it. Deliberately NOT
  // a slider — the whole point of this control is that there is no more
  // draggable line/track (spec §1.2).
  const anchor = useRef<number | null>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  function pickMonth(m: number) {
    if (anchor.current === null) {
      anchor.current = m;
      setFrom(m);
      setTo(m);
      return;
    }
    const a = anchor.current;
    setFrom(Math.min(a, m));
    setTo(Math.max(a, m));
    anchor.current = null;
  }

  function handleKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key !== 'Tab' || !containerRef.current) return;
    const nodes = Array.from(containerRef.current.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR));
    if (!nodes.length) return;
    const first = nodes[0];
    const last = nodes[nodes.length - 1];
    // Manual focus trap: Popover isn't a full trap by design (see its own
    // comment), so the date panel — which the spec explicitly requires to
    // trap focus — implements the cycle itself, scoped to its own subtree.
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  function apply() {
    onApply({ year, monthFrom: from, monthTo: to });
    dispatchEscape();
  }

  return (
    <div ref={containerRef} onKeyDown={handleKeyDown} className="flex w-72 flex-col gap-3 p-2">
      <Select
        label="Year"
        value={String(year)}
        onChange={(e) => setYear(Number(e.target.value))}
        options={years.map((y) => ({ value: String(y), label: String(y) }))}
      />
      <div className="flex flex-col gap-1.5">
        <span className="text-small font-bold uppercase tracking-[0.08em] text-muted">Months</span>
        <MonthGrid year={year} from={from} to={to} onPick={pickMonth} />
        <p className="text-small text-ink-muted" aria-live="polite">
          {formatDateRange({ year, monthFrom: from, monthTo: to })}
        </p>
      </div>
      <div className="mt-1 flex items-center justify-end gap-2 border-t border-border/10 pt-2">
        <Button type="button" variant="ghost" size="sm" onClick={dispatchEscape}>
          Cancel
        </Button>
        <Button type="button" variant="primary" size="sm" onClick={apply}>
          Apply
        </Button>
      </div>
    </div>
  );
}

/**
 * Replaces the reference's yearField() <select> + rangeField() dual-range
 * slider (the visible horizontal line, docs/UI-REDESIGN-SPEC.md §1.2) with
 * a single trigger button that opens a popover. Enter/Space open it
 * (native <button>), Escape closes it and returns focus to the trigger
 * (ui/Popover.tsx), Tab is trapped inside the panel while open
 * (DateRangePanel's own handler), and nothing is applied to the parent
 * until "Apply" is pressed.
 */
export function DateRangePopover({ years, value, onApply }: DateRangePopoverProps) {
  return (
    <Popover
      align="end"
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
          <CalendarIcon className="h-4 w-4 text-muted" />
          {formatDateRange(value)}
        </button>
      )}
    >
      <DateRangePanel years={years} committed={value} onApply={onApply} />
    </Popover>
  );
}
