import { useState } from 'react';
import { Button } from '../../ui';
import { CosmosViewCard } from '../CosmosViewCard';
import type { CosmosStyle } from '../cosmographPresets';
import { FilterBar } from '../FilterBar';
import { defaultFilterState } from '../filters';
import type { Selection } from '../DetailPanel';
import type { GraphEdge, GraphNode, GraphPathResponse, GraphStats } from '../types';
import { useExplorerGraphData } from './useExplorerGraphData';

export const DEFAULT_COSMOS_FOCUS = 'cat:dengue';

interface CosmosViewProps {
  selection: Selection;
  onSelectNode: (id: string) => void;
  onSelectEdge: (id: string, edge: GraphEdge) => void;
  onClearSelection: () => void;
  pathResult: GraphPathResponse | undefined;
  onStatsChange: (s: GraphStats | undefined) => void;
  onNodesInViewChange: (nodes: GraphNode[]) => void;
}

/**
 * Same free-traversal-from-a-focus-node view as ExplorerView (KG-VIZ-SPEC
 * §4.4, same data pipeline via useExplorerGraphData), rendered through
 * cosmograph (GPU force layout) instead of Cytoscape — the "floating,
 * spread apart, never quite settles" look. A separate tab rather than a
 * toggle on Explorer because the two renderers have fundamentally
 * different layout controls (discrete dagre/fcose/concentric vs.
 * continuous force + 2D/3D) and this keeps both fully independent.
 *
 * Local focus/depth (not lifted into GraphScreen) — this tab isn't wired
 * into the cross-view "focus this entity" drill-down other views use, so
 * there's no shared state it needs to participate in.
 */
export function CosmosView({
  selection,
  onSelectNode,
  onSelectEdge,
  onClearSelection,
  pathResult,
  onStatsChange,
  onNodesInViewChange,
}: CosmosViewProps) {
  const [focusId, setFocusId] = useState(DEFAULT_COSMOS_FOCUS);
  const [depth, setDepth] = useState(2);
  const [dimensions, setDimensions] = useState<'2' | '3'>('2');
  const [cosmosStyle, setCosmosStyle] = useState<CosmosStyle>('classic');
  const [filterState, setFilterState] = useState(() => {
    const s = defaultFilterState();
    s.edgeClasses.delete('reporting');
    return s;
  });

  const { graphQ, unionNodes, unionEdges, filtered, maxWeight, highlight } = useExplorerGraphData({
    focusId,
    depth,
    filterState,
    pathResult,
    onStatsChange,
    onNodesInViewChange,
  });

  return (
    <CosmosViewCard
      title="Cosmos"
      description={
        <>
          Focus: <FocusControl focusId={focusId} onFocusChange={setFocusId} /> · {depth} hop{depth > 1 ? 's' : ''}
          {' · '}
          <DepthControl depth={depth} onDepthChange={setDepth} />
        </>
      }
      nodes={filtered.nodes}
      edges={filtered.edges}
      dimensions={dimensions}
      onDimensionsChange={setDimensions}
      cosmosStyle={cosmosStyle}
      onCosmosStyleChange={setCosmosStyle}
      selection={selection}
      onSelectNode={onSelectNode}
      onSelectEdge={onSelectEdge}
      onBackgroundClick={onClearSelection}
      highlightNodeIds={highlight?.nodeIds}
      highlightEdgeIds={highlight?.edgeIds}
      ariaLabel={`Knowledge graph cosmos view, focused on ${focusId}, depth ${depth}`}
      isLoading={graphQ.isLoading}
      loadingLabel="Loading knowledge graph — first request after a backend restart can take a few seconds…"
      errorNode={graphQ.isError ? <p className="text-body text-risk-high">Could not load /api/graph. Is the backend running on :8000?</p> : undefined}
      filterSlot={
        <FilterBar
          state={filterState}
          onChange={setFilterState}
          maxWeight={maxWeight}
          reasons={filtered.reasons}
          shownCounts={{ nodes: filtered.nodes.length, edges: filtered.edges.length }}
          totalCounts={{ nodes: unionNodes.length, edges: unionEdges.length }}
          serverMessage={graphQ.data?.truncated ? graphQ.data.message : undefined}
        />
      }
    />
  );
}

function DepthControl({ depth, onDepthChange }: { depth: number; onDepthChange: (d: number) => void }) {
  return (
    <span role="radiogroup" aria-label="Neighbour expansion depth" className="inline-flex gap-1 rounded bg-surface-sunk p-0.5 align-middle">
      {[1, 2, 3].map((d) => (
        <Button
          key={d}
          type="button"
          variant={d === depth ? 'primary' : 'ghost'}
          size="sm"
          className="!h-6 !px-2 !text-small"
          aria-pressed={d === depth}
          onClick={() => onDepthChange(d)}
        >
          {d}h
        </Button>
      ))}
    </span>
  );
}

function FocusControl({ focusId, onFocusChange }: { focusId: string; onFocusChange: (id: string) => void }) {
  const [draft, setDraft] = useState(focusId);

  function commit() {
    if (draft.trim()) onFocusChange(draft.trim());
  }

  // A <button>/<input> pair, not a <form> — this renders inside the
  // GraphViewCard-style header's <p className="text-body">, and <form>
  // is not valid HTML inside <p> (React flagged the DOM nesting live
  // 2026-09-14). Enter-to-submit is wired by hand instead.
  return (
    <span className="inline-flex items-center gap-1 align-middle">
      <input
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault();
            commit();
          }
        }}
        aria-label="Focus entity id"
        className="h-6 w-40 rounded border border-border/25 bg-surface px-1.5 text-small text-ink"
      />
      <Button type="button" variant="ghost" size="sm" className="!h-6 !px-2 !text-small" onClick={commit}>
        Go
      </Button>
    </span>
  );
}
