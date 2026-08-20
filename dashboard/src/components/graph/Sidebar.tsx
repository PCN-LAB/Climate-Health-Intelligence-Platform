import { useState } from 'react';
import { Button, Pill, Skeleton } from '../ui';
import { useGraphSearch } from './api';
import { DetailPanel, type Selection } from './DetailPanel';
import { getNodeVisual, normalizeNodeClass, resolveColors } from './visualEncoding';
import type { GraphNode, GraphPathResponse, GraphStats } from './types';

interface SidebarProps {
  stats: GraphStats | undefined;
  statsLoading: boolean;
  onFocusEntity: (id: string) => void;
  selection: Selection;
  nodesInView: GraphNode[];
  onClearSelection: () => void;
  onReset: () => void;
  pathQuery: { from?: string; to?: string };
  onPathQueryChange: (q: { from?: string; to?: string }) => void;
  pathResult: GraphPathResponse | undefined;
  pathLoading: boolean;
  truncationMessage?: string;
}

export function Sidebar({
  stats,
  statsLoading,
  onFocusEntity,
  selection,
  nodesInView,
  onClearSelection,
  onReset,
  pathQuery,
  onPathQueryChange,
  pathResult,
  pathLoading,
  truncationMessage,
}: SidebarProps) {
  return (
    <div className="flex h-full min-h-0 flex-col gap-4 overflow-y-auto pr-1">
      <EntitySearch onPick={onFocusEntity} />

      <section aria-label="Graph statistics" className="grid grid-cols-2 gap-2">
        <StatTile label="Entities" value={stats?.entities} loading={statsLoading} />
        <StatTile label="Links" value={stats?.relations} loading={statsLoading} />
        <StatTile label="Avg degree" value={stats?.avg_degree?.toFixed(2)} loading={statsLoading} />
        <StatTile label="Density" value={stats?.density?.toFixed(4)} loading={statsLoading} />
      </section>

      {truncationMessage && (
        <p role="status" className="rounded border border-risk-med/40 bg-risk-med-wash px-2 py-1.5 text-small text-risk-med">
          Truncated: {truncationMessage}
        </p>
      )}

      <TracePathPanel pathQuery={pathQuery} onPathQueryChange={onPathQueryChange} pathResult={pathResult} pathLoading={pathLoading} />

      <Button variant="secondary" size="sm" onClick={onReset} className="self-start">
        Reset view
      </Button>

      <DetailPanel selection={selection} nodesInView={nodesInView} onClose={onClearSelection} />
    </div>
  );
}

function StatTile({ label, value, loading }: { label: string; value: string | number | undefined; loading: boolean }) {
  return (
    <div className="rounded-md border border-border/10 bg-surface p-2.5 shadow-sm">
      <p className="text-small font-bold uppercase tracking-[0.06em] text-muted">{label}</p>
      {loading ? <Skeleton className="mt-1 h-6 w-12" /> : <p className="mt-0.5 text-h2 text-ink">{value ?? '—'}</p>}
    </div>
  );
}

function EntitySearch({ onPick }: { onPick: (id: string) => void }) {
  const [q, setQ] = useState('');
  const searchQ = useGraphSearch(q);
  const colors = resolveColors();

  return (
    <section aria-label="Entity search" className="flex flex-col gap-1.5">
      <label htmlFor="graph-entity-search" className="text-small font-bold uppercase tracking-[0.08em] text-muted">
        Search entities
      </label>
      <input
        id="graph-entity-search"
        type="search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="e.g. dengue, PITB, Hyderabad…"
        className="h-control rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
      />
      {q.trim().length >= 2 && (
        <ul className="flex max-h-56 flex-col gap-0.5 overflow-y-auto rounded border border-border/10 bg-surface p-1 shadow-sm">
          {searchQ.isLoading && <li className="px-2 py-1 text-small text-muted">Searching…</li>}
          {searchQ.data?.items.length === 0 && <li className="px-2 py-1 text-small text-muted">No matches.</li>}
          {searchQ.data?.items.map((item) => {
            const cls = normalizeNodeClass({ id: item.id, type: item.type, attrs: {} });
            const visual = getNodeVisual(cls);
            return (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => onPick(item.id)}
                  title={visual.label}
                  className="flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left text-body text-ink-2 hover:bg-surface-sunk focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
                >
                  <span
                    className="inline-block h-2.5 w-2.5 flex-none rounded-full"
                    style={{ backgroundColor: colors.node[cls] }}
                    aria-hidden="true"
                  />
                  <span className="min-w-0 flex-1 truncate">{item.label}</span>
                  <span className="flex-none text-small text-muted">deg {item.degree}</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function TracePathPanel({
  pathQuery,
  onPathQueryChange,
  pathResult,
  pathLoading,
}: {
  pathQuery: { from?: string; to?: string };
  onPathQueryChange: (q: { from?: string; to?: string }) => void;
  pathResult: GraphPathResponse | undefined;
  pathLoading: boolean;
}) {
  const [fromQuery, setFromQuery] = useState('');
  const [toQuery, setToQuery] = useState('');
  const fromSearchQ = useGraphSearch(fromQuery);
  const toSearchQ = useGraphSearch(toQuery);

  return (
    <section aria-label="Trace strongest path" className="flex flex-col gap-1.5">
      <h3 className="text-h3 text-ink">Trace strongest path</h3>
      <p className="text-small text-muted">Dijkstra over the concept graph — prefers observed/mechanistic edges over bulk co-location.</p>

      <label htmlFor="path-from" className="text-small font-bold uppercase tracking-[0.06em] text-muted">
        From
      </label>
      <input
        id="path-from"
        type="search"
        value={pathQuery.from ?? fromQuery}
        onChange={(e) => {
          setFromQuery(e.target.value);
          onPathQueryChange({ ...pathQuery, from: undefined });
        }}
        placeholder="Search a source entity…"
        className="h-control rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
      />
      {fromQuery.trim().length >= 2 && !pathQuery.from && (
        <ul className="flex max-h-32 flex-col gap-0.5 overflow-y-auto rounded border border-border/10 bg-surface p-1 shadow-sm">
          {fromSearchQ.data?.items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => {
                  onPathQueryChange({ ...pathQuery, from: item.id });
                  setFromQuery(item.label);
                }}
                className="w-full truncate rounded-sm px-2 py-1 text-left text-body text-ink-2 hover:bg-surface-sunk"
              >
                {item.label}
              </button>
            </li>
          ))}
        </ul>
      )}

      <label htmlFor="path-to" className="text-small font-bold uppercase tracking-[0.06em] text-muted">
        To
      </label>
      <input
        id="path-to"
        type="search"
        value={toQuery}
        onChange={(e) => setToQuery(e.target.value)}
        placeholder="Search a target entity…"
        className="h-control rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
      />
      {toQuery.trim().length >= 2 && (
        <ul className="flex max-h-32 flex-col gap-0.5 overflow-y-auto rounded border border-border/10 bg-surface p-1 shadow-sm">
          {toSearchQ.data?.items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => {
                  onPathQueryChange({ ...pathQuery, to: item.id });
                  setToQuery('');
                }}
                className="w-full truncate rounded-sm px-2 py-1 text-left text-body text-ink-2 hover:bg-surface-sunk"
              >
                {item.label}
              </button>
            </li>
          ))}
        </ul>
      )}
      {pathQuery.to && (
        <p className="text-small text-muted">
          To: {pathQuery.to}{' '}
          <button type="button" onClick={() => onPathQueryChange({})} className="underline">
            clear
          </button>
        </p>
      )}

      {pathLoading && <Skeleton className="h-16 w-full" />}
      {pathResult && (
        <div className="rounded border border-border/10 bg-surface p-2 text-small">
          {!pathResult.found ? (
            <p className="text-ink-muted">No path within the hop limit — {pathResult.reason ?? 'not connected closely enough.'}</p>
          ) : (
            <ol className="flex flex-col gap-1">
              {pathResult.edges.map((e, i) => (
                <li key={i} className="text-ink-2">
                  <span className="font-semibold">{pathResult.nodes[i]?.label}</span> —{e.label}→{' '}
                  <Pill tone={e.epistemic_status === 'observed' ? 'low' : e.epistemic_status === 'asserted' ? 'info' : 'med'}>
                    {e.epistemic_status}
                  </Pill>
                </li>
              ))}
              <li className="font-semibold text-ink">{pathResult.nodes[pathResult.nodes.length - 1]?.label}</li>
            </ol>
          )}
        </div>
      )}
    </section>
  );
}
