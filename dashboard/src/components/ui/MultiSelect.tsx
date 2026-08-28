import { useState, useRef, useEffect } from 'react';
import { cn } from './cn';

export interface MultiSelectOption {
  value: string;
  label: string;
}

interface MultiSelectProps {
  label: string;
  selectedValues: string[];
  onChange: (values: string[]) => void;
  options: MultiSelectOption[];
  className?: string;
}

export function MultiSelect({
  label,
  selectedValues,
  onChange,
  options,
  className,
}: MultiSelectProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  const filtered = options.filter((opt) =>
    opt.label.toLowerCase().includes(search.toLowerCase()),
  );

  const isAllSelected = options.length > 0 && selectedValues.length === options.length;

  const toggleOption = (val: string) => {
    if (selectedValues.includes(val)) {
      if (selectedValues.length === 1) return; // keep at least 1 selected
      onChange(selectedValues.filter((v) => v !== val));
    } else {
      onChange([...selectedValues, val]);
    }
  };

  const handleSelectAll = () => {
    if (isAllSelected) {
      // If all are selected, reset to the first option
      onChange([options[0]?.value ?? '']);
    } else {
      onChange(options.map((o) => o.value));
    }
  };

  const displayText =
    selectedValues.length === 0
      ? 'Select disease...'
      : isAllSelected
        ? 'All diseases'
        : selectedValues.length === 1
          ? options.find((o) => o.value === selectedValues[0])?.label ?? selectedValues[0]
          : `${options.find((o) => o.value === selectedValues[0])?.label ?? selectedValues[0]} (+${selectedValues.length - 1})`;

  return (
    <div ref={containerRef} className={cn('relative flex flex-col gap-1', className)}>
      <label className="text-small font-bold uppercase tracking-[0.08em] text-muted">
        {label}
      </label>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className={cn(
          'flex h-control items-center justify-between gap-2 rounded border border-border/20 bg-surface px-3 text-left text-body font-semibold text-ink-2',
          'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
        )}
      >
        <span className="truncate">{displayText}</span>
        <span className="text-xs text-muted">▼</span>
      </button>

      {open && (
        <div className="absolute left-0 top-full z-50 mt-1 max-h-80 w-80 overflow-hidden rounded-md border border-border/20 bg-surface shadow-xl flex flex-col">
          <div className="border-b border-border/10 p-2">
            <input
              type="text"
              placeholder="Search diseases..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded border border-border/20 bg-surface-sunk px-2.5 py-1 text-small text-ink outline-none focus:border-accent"
              autoFocus
            />
          </div>

          <div className="flex items-center justify-between border-b border-border/10 px-3 py-1.5 text-xs text-muted">
            <span>{isAllSelected ? 'All diseases selected' : `${selectedValues.length} of ${options.length} selected`}</span>
            <div className="flex items-center gap-2">
              {!isAllSelected && (
                <button
                  type="button"
                  onClick={() => onChange(options.map((o) => o.value))}
                  className="font-semibold text-accent hover:underline"
                >
                  Select all
                </button>
              )}
              {selectedValues.length > 1 && (
                <button
                  type="button"
                  onClick={() => onChange([selectedValues[0] || options[0]?.value || ''])}
                  className="text-muted hover:underline"
                >
                  Reset
                </button>
              )}
            </div>
          </div>

          <div className="max-h-56 overflow-y-auto p-1">
            {!search && (
              <label
                className={cn(
                  'flex cursor-pointer items-center gap-2.5 rounded border-b border-border/10 px-2.5 py-1.5 text-small font-semibold hover:bg-surface-sunk',
                  isAllSelected && 'bg-accent/10 text-accent-ink',
                )}
              >
                <input
                  type="checkbox"
                  checked={isAllSelected}
                  onChange={handleSelectAll}
                  className="h-4 w-4 rounded accent-accent"
                />
                <span className="truncate">Select all diseases ({options.length})</span>
              </label>
            )}
            {filtered.map((opt) => {
              const isChecked = selectedValues.includes(opt.value);
              return (
                <label
                  key={opt.value}
                  className={cn(
                    'flex cursor-pointer items-center gap-2.5 rounded px-2.5 py-1.5 text-small hover:bg-surface-sunk',
                    isChecked && 'font-semibold text-accent-ink',
                  )}
                >
                  <input
                    type="checkbox"
                    checked={isChecked}
                    onChange={() => toggleOption(opt.value)}
                    className="h-4 w-4 rounded accent-accent"
                  />
                  <span className="truncate">{opt.label}</span>
                </label>
              );
            })}
            {filtered.length === 0 && (
              <div className="p-3 text-center text-small text-muted">
                No diseases matching &quot;{search}&quot;
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
