import { useEffect, useMemo, useState } from 'react';
import { Select } from '../../ui';
import { GraphApiError, useGraphNode, useObservationGraph } from '../api';
import { GraphViewCard } from '../GraphViewCard';
import type { LayoutName } from '../CytoscapeGraph';
import { buildObservationAnatomy } from './observationAnatomy';
import type { Selection } from '../DetailPanel';
import { EMPTY_EDGES, EMPTY_NODES, type GraphEdge, type GraphNode } from '../types';

interface ObservationViewProps {
  selection: Selection;
  onSelectNode: (id: string) => void;
  onSelectEdge: (id: string, edge: GraphEdge) => void;
  onClearSelection: () => void;
  onNodesInViewChange: (nodes: GraphNode[]) => void;
}

// Four REAL individuals, one per data state (spec §5's tri-state-plus-gap:
// reported / zero / rank_censored / not_reported), found live against the
// running backend 2026-08-20 via /api/graph?district=&category=&epiweek=
// and confirmed resolvable through /api/graph/node/{id}. Not synthetic —
// every id below is a real row from the store.
const PRESETS = [
  { id: 'obs/disease/131907', label: 'Reported — Dengue, Hyderabad (PK211), 2024-W16, 362 cases' },
  { id: 'obs/disease/114798', label: 'Zero — Measles, Abbottabad (PK501), 2024-W04, 0 cases (a real zero, not a gap)' },
  { id: 'rc/60407', label: 'Rank-censored — Dengue, Hyderabad (PK211), 2024-W10, true value ≤ 1 (rank 9)' },
  { id: 'gap/disease/101787', label: 'Not reported — Dengue, PK724, 2025-W48 (no bulletin row exists for this cell)' },
];

/**
 * KG-VIZ-SPEC §4.3 — one fact exploded into its SOSA parts with
 * provenance, including the ReportingGap and RankCensored variants so all
 * four data states are inspectable (task requirement 3). Tries the
 * dedicated `/api/graph/observation/{id}` first (404 as of 2026-08-20 —
 * sibling worker in progress); falls back to assembling the same shape
 * client-side from the already-live `/api/graph/node/{id}` raw lookup
 * (see observationAnatomy.ts) so the view works today.
 */
export function ObservationView({ selection, onSelectNode, onSelectEdge, onClearSelection, onNodesInViewChange }: ObservationViewProps) {
  const [layout, setLayout] = useState<LayoutName>('dagre');
  const [pickedId, setPickedId] = useState(PRESETS[0].id);
  const [customId, setCustomId] = useState('');
  const activeId = customId.trim() || pickedId;

  const dedicatedQ = useObservationGraph(activeId);
  const notImplemented = dedicatedQ.error instanceof GraphApiError && dedicatedQ.error.status === 404;
  const realErr = dedicatedQ.isError && !notImplemented;
  const usingFallback = notImplemented;

  const rawQ = useGraphNode(usingFallback ? activeId : undefined);

  const fallback = useMemo(() => {
    if (!rawQ.data) return null;
    return buildObservationAnatomy(activeId, rawQ.data);
  }, [rawQ.data, activeId]);

  const nodes = usingFallback ? (fallback?.nodes ?? EMPTY_NODES) : (dedicatedQ.data?.nodes ?? EMPTY_NODES);
  const edges = usingFallback ? (fallback?.edges ?? EMPTY_EDGES) : (dedicatedQ.data?.edges ?? EMPTY_EDGES);

  useEffect(() => {
    onNodesInViewChange(nodes);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes]);

  return (
    <GraphViewCard
      title="Observation anatomy"
      description={
        <span className="flex flex-wrap items-center gap-2">
          <span>
            {usingFallback && <span className="text-risk-med">/api/graph/observation not deployed yet (polling) — assembled client-side from live per-attribute lookups. </span>}
            One fact exploded into its SOSA parts, with provenance.
          </span>
        </span>
      }
      nodes={nodes}
      edges={edges}
      layout={layout}
      onLayoutChange={setLayout}
      edgeLabelMode="always"
      concentricFocusId={activeId}
      selection={selection}
      onSelectNode={onSelectNode}
      onSelectEdge={onSelectEdge}
      onBackgroundClick={onClearSelection}
      ariaLabel={`Observation anatomy for ${activeId}`}
      isLoading={dedicatedQ.isLoading || (usingFallback && rawQ.isLoading)}
      loadingLabel="Loading observation…"
      errorNode={
        realErr ? (
          <p className="text-body text-risk-high">/api/graph/observation errored: {(dedicatedQ.error as GraphApiError).message}</p>
        ) : usingFallback && rawQ.isError ? (
          <p className="text-body text-risk-high">
            Could not resolve "{activeId}" via /api/graph/node — check the id (raw graph-store local path, e.g. obs/disease/131907).
          </p>
        ) : undefined
      }
      filterSlot={
        <div className="flex flex-wrap items-end gap-2">
          <div className="min-w-[280px] flex-1">
            <Select
              label="Example (one per data state)"
              value={pickedId}
              onChange={(e) => {
                setPickedId(e.target.value);
                setCustomId('');
              }}
              options={PRESETS.map((p) => ({ value: p.id, label: p.label }))}
            />
          </div>
          <div className="min-w-[200px]">
            <label htmlFor="obs-custom-id" className="text-small font-bold uppercase tracking-[0.08em] text-muted">
              Or inspect any raw id
            </label>
            <input
              id="obs-custom-id"
              type="text"
              value={customId}
              onChange={(e) => setCustomId(e.target.value)}
              placeholder="e.g. obs/disease/136987"
              className="h-control w-full rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
            />
          </div>
        </div>
      }
    />
  );
}
