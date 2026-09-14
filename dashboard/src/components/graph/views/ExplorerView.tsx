import { useState } from 'react';
import { Button } from '../../ui';
import { FilterBar } from '../FilterBar';
import { defaultFilterState } from '../filters';
import { GraphViewCard } from '../GraphViewCard';
import type { LayoutName } from '../CytoscapeGraph';
import { ALL_EDGE_CLASSES } from '../visualEncoding';
import type { Selection } from '../DetailPanel';
import type { GraphEdge, GraphNode, GraphPathResponse, GraphStats } from '../types';
import { useExplorerGraphData } from './useExplorerGraphData';

export const DEFAULT_FOCUS = 'cat:dengue';

interface ExplorerViewProps {
  focusId: string;
  depth: number;
  onDepthChange: (d: number) => void;
  selection: Selection;
  onSelectNode: (id: string) => void;
  onSelectEdge: (id: string, edge: GraphEdge) => void;
  onClearSelection: () => void;
  pathResult: GraphPathResponse | undefined;
  onStatsChange: (s: GraphStats | undefined) => void;
  onNodesInViewChange: (nodes: GraphNode[]) => void;
}

/**
 * Free traversal from a focus node (KG-VIZ-SPEC §4.4). Defaults to hiding
 * the `REPORTS` bulk-reporting mesh at the SERVER (never fetches the
 * 40-identical-spokes fan in the first place, not just hides it after the
 * fact) — the exact thing the lead rejected the old screen for. Every
 * other axis (edge class, epistemic status, weight) is an explicit,
 * user-controlled client-side filter with a status line stating what's
 * hidden and why (FilterBar.tsx).
 */
export function ExplorerView({
  focusId,
  depth,
  onDepthChange,
  selection,
  onSelectNode,
  onSelectEdge,
  onClearSelection,
  pathResult,
  onStatsChange,
  onNodesInViewChange,
}: ExplorerViewProps) {
  const [layout, setLayout] = useState<LayoutName>('fcose');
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
    <GraphViewCard
      title="Explorer"
      description={
        <>
          Focus: {focusId} · {depth} hop{depth > 1 ? 's' : ''}
          {' · '}
          <DepthControl depth={depth} onDepthChange={onDepthChange} />
        </>
      }
      nodes={filtered.nodes}
      edges={filtered.edges}
      layout={layout}
      onLayoutChange={setLayout}
      edgeLabelMode="hover"
      concentricFocusId={focusId}
      selection={selection}
      onSelectNode={onSelectNode}
      onSelectEdge={onSelectEdge}
      onBackgroundClick={onClearSelection}
      highlightNodeIds={highlight?.nodeIds}
      highlightEdgeIds={highlight?.edgeIds}
      ariaLabel={`Knowledge graph explorer, focused on ${focusId}, depth ${depth}`}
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

export const EXPLORER_ALL_EDGE_CLASSES = ALL_EDGE_CLASSES;
