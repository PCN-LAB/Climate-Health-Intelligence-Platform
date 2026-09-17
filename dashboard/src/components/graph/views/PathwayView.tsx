import { useEffect, useMemo, useState } from 'react';
import { GraphApiError, useGraphQuery, usePathwayGraph } from '../api';
import { GraphViewCard } from '../GraphViewCard';
import type { LayoutName } from '../CytoscapeGraph';
import type { Selection } from '../DetailPanel';
import { EMPTY_EDGES, EMPTY_NODES, type GraphEdge, type GraphNode } from '../types';

interface PathwayViewProps {
  selection: Selection;
  onSelectNode: (id: string) => void;
  onSelectEdge: (id: string, edge: GraphEdge) => void;
  onClearSelection: () => void;
  onNodesInViewChange: (nodes: GraphNode[]) => void;
}

// The flagship story (API-CONTRACT.md): Precipitation -[hypothesized]->
// StandingWaterEvent -[hypothesized]-> AedesContainerSurveillance
// (grounded in 30,412 REAL PITB-DSS entomological readings across 36
// districts) -[hypothesized]-> Dengue, plus a direct CORRELATES_WITH
// climate -> dengue edge per predictor, backed by a real censoring-aware
// MLE + cluster bootstrap (pipeline/analysis/compute_pathway_edge_weights.py)
// rather than a hardcoded literal — see visualEncoding.ts's
// getCorrelationStats/SIGNIFICANCE_LABEL for how significance is surfaced.
const CHAIN_NODE_IDS = ['climate:Precipitation', 'hazard:StandingWaterEvent', 'vector:AedesContainerSurveillance', 'cat:dengue'];
const EXTRA_NODE_IDS = ['climate:AirTemperature'];
const CHAIN_EDGE_TYPES = new Set(['INCREASES', 'ENABLES', 'CORRELATES_WITH', 'MONITORS']);

/**
 * KG-VIZ-SPEC §4.2 — observed vs hypothesized clearly distinguished by
 * line style (solid vs dashed). `/api/graph/pathway` 404s as of
 * 2026-08-20 (sibling worker in progress); degrades to deriving the exact
 * same flagship chain from the live domain-overview `/api/graph` response
 * instead of blocking, and upgrades automatically once the endpoint ships.
 */
export function PathwayView({ selection, onSelectNode, onSelectEdge, onClearSelection, onNodesInViewChange }: PathwayViewProps) {
  const [layout, setLayout] = useState<LayoutName>('dagre');
  // Grounding OFF by default. The chain itself is 5 nodes; the 36 districts that ground
  // the vector node are supporting evidence, and when drawn they form a wide flat row that
  // squashes the actual causal story into an unreadable sliver. Opt in instead.
  const [showGrounding, setShowGrounding] = useState(false);
  const pathwayQ = usePathwayGraph(showGrounding);
  const overviewQ = useGraphQuery({});

  const notImplemented = pathwayQ.error instanceof GraphApiError && pathwayQ.error.status === 404;
  const realErr = pathwayQ.isError && !notImplemented;
  const usingFallback = notImplemented;

  const fallback = useMemo(() => {
    if (!overviewQ.data) return { nodes: EMPTY_NODES, edges: EMPTY_EDGES };
    const wantIds = new Set([...CHAIN_NODE_IDS, ...EXTRA_NODE_IDS]);
    const nodes = overviewQ.data.nodes.filter((n) => wantIds.has(n.id));
    const foundIds = new Set(nodes.map((n) => n.id));
    const edges = overviewQ.data.edges.filter((e) => CHAIN_EDGE_TYPES.has(e.type) && foundIds.has(e.source) && foundIds.has(e.target));
    return { nodes, edges };
  }, [overviewQ.data]);

  const nodes = usingFallback ? fallback.nodes : (pathwayQ.data?.nodes ?? EMPTY_NODES);
  const edges = usingFallback ? fallback.edges : (pathwayQ.data?.edges ?? EMPTY_EDGES);

  useEffect(() => {
    onNodesInViewChange(nodes);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes]);

  const vectorNode = nodes.find((n) => n.id === 'vector:AedesContainerSurveillance');
  const nObs = vectorNode?.attrs?.n_observations as number | undefined;
  const nDistricts = vectorNode?.attrs?.districts_covered as number | undefined;

  return (
    <GraphViewCard
      title="Causal pathway"
      description={
        <>
          {usingFallback && (
            <span className="text-risk-med">/api/graph/pathway not deployed yet (polling every 20s) — showing the flagship chain derived from /api/graph. </span>
          )}
          How a climate signal becomes a health risk — solid edges are observed, dashed are hypothesized. The two
          climate→dengue correlation edges are real censoring-aware statistical fits (not literals): faint means the
          95% bootstrap CI crossed zero and the association is not statistically significant, full opacity means it
          is — click either edge for the exact β, CI, and p-value.
          {nObs !== undefined && (
            <>
              {' '}
              The vector node is grounded in {nObs.toLocaleString()} real PITB-DSS readings across {nDistricts} districts; the
              mechanistic arrows around it are hypothesized (standard vector ecology, not directly measured here).
            </>
          )}{' '}
          <label className="mt-1 inline-flex cursor-pointer select-none items-center gap-1.5 align-middle text-small text-ink-2">
            <input
              type="checkbox"
              className="h-3.5 w-3.5 accent-[rgb(var(--color-accent-ink))]"
              checked={showGrounding}
              onChange={(e) => setShowGrounding(e.target.checked)}
            />
            Show the {nDistricts ?? 36} districts grounding the vector node
          </label>
        </>
      }
      nodes={nodes}
      edges={edges}
      layout={layout}
      onLayoutChange={setLayout}
      edgeLabelMode="always"
      selection={selection}
      onSelectNode={onSelectNode}
      onSelectEdge={onSelectEdge}
      onBackgroundClick={onClearSelection}
      ariaLabel="Causal pathway: precipitation to dengue risk"
      isLoading={pathwayQ.isLoading || (usingFallback && overviewQ.isLoading)}
      loadingLabel="Loading causal pathway…"
      errorNode={
        realErr ? (
          <p className="text-body text-risk-high">/api/graph/pathway errored: {(pathwayQ.error as GraphApiError).message}</p>
        ) : usingFallback && overviewQ.isError ? (
          <p className="text-body text-risk-high">Fallback /api/graph also failed — is the backend running on :8000?</p>
        ) : undefined
      }
    />
  );
}
