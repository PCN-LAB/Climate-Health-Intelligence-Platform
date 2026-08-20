import { ALL_EDGE_CLASSES, ALL_EPISTEMIC_STATUSES, getEdgeClassVisual } from './visualEncoding';
import type { GraphFilterState } from './filters';
import type { EdgeClass, EpistemicStatus } from './types';

interface FilterBarProps {
  state: GraphFilterState;
  onChange: (next: GraphFilterState) => void;
  maxWeight: number;
  reasons: string[];
  shownCounts: { nodes: number; edges: number };
  totalCounts: { nodes: number; edges: number };
  /** Extra server-side truncation note (verbatim from the API, per task
   * requirement: "surface its `message` verbatim"). */
  serverMessage?: string;
}

/**
 * Explicit, user-controlled filters (edge class / epistemic status / min
 * weight) plus a status line stating exactly what's hidden and why — the
 * direct answer to "no silent capping anywhere" (task requirement 4).
 */
export function FilterBar({ state, onChange, maxWeight, reasons, shownCounts, totalCounts, serverMessage }: FilterBarProps) {
  function toggleEdgeClass(cls: EdgeClass) {
    const next = new Set(state.edgeClasses);
    if (next.has(cls)) next.delete(cls);
    else next.add(cls);
    onChange({ ...state, edgeClasses: next });
  }
  function toggleEpistemic(status: EpistemicStatus) {
    const next = new Set(state.epistemicStatuses);
    if (next.has(status)) next.delete(status);
    else next.add(status);
    onChange({ ...state, epistemicStatuses: next });
  }

  const allShown = shownCounts.edges === totalCounts.edges && shownCounts.nodes === totalCounts.nodes && !serverMessage;

  return (
    <div className="flex flex-col gap-2 rounded border border-border/10 bg-surface p-2.5">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <fieldset className="flex items-center gap-1.5">
          <legend className="sr-only">Filter by edge class</legend>
          <span className="text-small font-bold uppercase tracking-[0.06em] text-muted">Edge class</span>
          {ALL_EDGE_CLASSES.map((cls) => {
            const v = getEdgeClassVisual(cls);
            const active = state.edgeClasses.has(cls);
            return (
              <button
                key={cls}
                type="button"
                aria-pressed={active}
                title={v.label}
                onClick={() => toggleEdgeClass(cls)}
                className={
                  'rounded-pill border px-2 py-0.5 text-small font-semibold transition-colors ' +
                  (active
                    ? 'border-accent-ink bg-accent-wash text-accent-ink'
                    : 'border-border/25 bg-surface text-muted line-through decoration-1')
                }
              >
                {cls}
              </button>
            );
          })}
        </fieldset>

        <fieldset className="flex items-center gap-1.5">
          <legend className="sr-only">Filter by epistemic status</legend>
          <span className="text-small font-bold uppercase tracking-[0.06em] text-muted">Status</span>
          {ALL_EPISTEMIC_STATUSES.map((status) => {
            const active = state.epistemicStatuses.has(status);
            return (
              <button
                key={status}
                type="button"
                aria-pressed={active}
                onClick={() => toggleEpistemic(status)}
                className={
                  'rounded-pill border px-2 py-0.5 text-small font-semibold transition-colors ' +
                  (active
                    ? 'border-accent-ink bg-accent-wash text-accent-ink'
                    : 'border-border/25 bg-surface text-muted line-through decoration-1')
                }
              >
                {status}
              </button>
            );
          })}
        </fieldset>

        {maxWeight > 1 && (
          <label className="flex items-center gap-1.5 text-small text-ink-2">
            <span className="font-bold uppercase tracking-[0.06em] text-muted">Min weight</span>
            <input
              type="range"
              min={0}
              max={maxWeight}
              step={Math.max(1, Math.round(maxWeight / 20))}
              value={state.minWeight}
              onChange={(e) => onChange({ ...state, minWeight: Number(e.target.value) })}
              className="w-28 accent-accent-ink"
            />
            <span className="tabular-nums text-muted">{state.minWeight}</span>
          </label>
        )}
      </div>

      <p role="status" className="text-small text-ink-muted">
        {allShown ? (
          <>
            Showing all {shownCounts.nodes} nodes / {shownCounts.edges} edges returned for this view.
          </>
        ) : (
          <>
            Showing {shownCounts.nodes} of {totalCounts.nodes} nodes, {shownCounts.edges} of {totalCounts.edges} edges.{' '}
            {reasons.join(' ')}
          </>
        )}
        {serverMessage && (
          <span className="mt-1 block rounded border border-risk-med/40 bg-risk-med-wash px-2 py-1 font-semibold text-risk-med">
            Server: {serverMessage}
          </span>
        )}
      </p>
    </div>
  );
}
