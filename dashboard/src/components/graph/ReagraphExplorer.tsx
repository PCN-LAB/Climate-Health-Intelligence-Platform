import { useMemo, useRef, useState } from 'react';
import { GraphCanvas, type GraphCanvasRef, type GraphEdge as ReaEdge, type GraphNode as ReaNode, type LayoutTypes } from 'reagraph';
import { Card, SegmentedControl } from '../ui';
import { useGraphQuery } from './api';
import { edgeId } from './elements';
import { getNodeVisual, normalizeEdgeClass, normalizeNodeClass, resolveColors } from './visualEncoding';

const FOCUS = 'cat:dengue';
const REPORTING_RAW_TYPE = 'REPORTS'; // same default exclusion as ExplorerView

const DEPTH_OPTIONS = [1, 2, 3].map((d) => ({ value: String(d), label: `${d}h` }));

const LAYOUT_OPTIONS: { value: LayoutTypes; label: string }[] = [
  { value: 'forceDirected2d', label: 'Force 2D' },
  { value: 'forceDirected3d', label: 'Force 3D' },
  { value: 'hierarchicalTd', label: 'Hierarchical' },
  { value: 'radialOut2d', label: 'Radial' },
];

/**
 * Standalone evaluation route — NOT wired into GraphScreen's tab set.
 * Renders the SAME /api/graph data and the SAME node/edge colour contract
 * (visualEncoding.ts) as the shipped Cytoscape Explorer, but through
 * reagraph (WebGL via react-three-fiber) instead, so the two can be
 * compared side by side on real data before deciding whether to adopt it.
 */
export default function ReagraphExplorer() {
  const [depth, setDepth] = useState('2');
  const [layoutType, setLayoutType] = useState<LayoutTypes>('forceDirected2d');
  const graphRef = useRef<GraphCanvasRef | null>(null);

  const graphQ = useGraphQuery({ focus: FOCUS, depth: Number(depth), exclude_edge_types: REPORTING_RAW_TYPE });

  const colors = useMemo(() => resolveColors(), []);

  const { nodes, edges } = useMemo(() => {
    const rawNodes = graphQ.data?.nodes ?? [];
    const rawEdges = graphQ.data?.edges ?? [];
    const nodeIds = new Set(rawNodes.map((n) => n.id));

    const nodes: ReaNode[] = rawNodes.map((n) => {
      const nodeClass = normalizeNodeClass(n);
      const visual = getNodeVisual(nodeClass);
      return {
        id: n.id,
        label: n.label,
        subLabel: visual.label,
        fill: colors.node[nodeClass],
        size: 4 + Math.min(10, Math.sqrt(Math.max(n.degree, 1)) * 2),
      };
    });

    const edges: ReaEdge[] = rawEdges
      .filter((e) => nodeIds.has(e.source) && nodeIds.has(e.target))
      .map((e) => ({
        id: edgeId(e),
        source: e.source,
        target: e.target,
        label: e.label || e.type,
        fill: colors.edge[normalizeEdgeClass(e)],
        dashed: e.epistemic_status === 'hypothesized',
      }));

    return { nodes, edges };
  }, [graphQ.data, colors]);

  return (
    <div data-chip-root className="flex h-[calc(100vh-3rem)] min-h-0 flex-col gap-3 p-4">
      <header className="flex flex-none flex-wrap items-baseline justify-between gap-4">
        <div>
          <h1 className="text-h1 text-ink">Knowledge graph — reagraph prototype</h1>
          <p className="text-body text-ink-muted">
            Same /api/graph data and colour contract as the Cytoscape Explorer, rendered with reagraph (WebGL) for
            comparison. Focus: {FOCUS}.
          </p>
        </div>
        <div className="flex flex-none flex-wrap items-center gap-2">
          <SegmentedControl aria-label="Depth" options={DEPTH_OPTIONS} value={depth} onChange={setDepth} />
          <SegmentedControl aria-label="Layout" options={LAYOUT_OPTIONS} value={layoutType} onChange={setLayoutType} />
        </div>
      </header>

      <Card density="comfortable" className="flex min-h-0 flex-1 flex-col">
        <Card.Body className="relative min-h-[220px] flex-1 p-0">
          {graphQ.isLoading && (
            <p className="grid h-full place-items-center text-body text-ink-muted">
              Loading knowledge graph — first request after a backend restart can take a few seconds…
            </p>
          )}
          {graphQ.isError && (
            <p className="grid h-full place-items-center text-body text-risk-high">
              Could not load /api/graph. Is the backend running on :8000?
            </p>
          )}
          {!graphQ.isLoading && !graphQ.isError && nodes.length === 0 && (
            <p className="grid h-full place-items-center text-body text-ink-muted">No elements to draw.</p>
          )}
          {!graphQ.isLoading && !graphQ.isError && nodes.length > 0 && (
            <GraphCanvas
              ref={graphRef}
              nodes={nodes}
              edges={edges}
              layoutType={layoutType}
              labelType="all"
              draggable
              sizingType="centrality"
              cameraMode={layoutType.endsWith('3d') ? 'rotate' : 'pan'}
            />
          )}
        </Card.Body>
      </Card>

      <p className="flex-none text-small text-ink-muted">
        {nodes.length.toLocaleString()} nodes · {edges.length.toLocaleString()} edges rendered
        {graphQ.data?.truncated ? ` · ${graphQ.data.message ?? 'server truncated this response'}` : ''}
      </p>
    </div>
  );
}
