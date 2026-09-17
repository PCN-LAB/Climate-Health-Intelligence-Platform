// Turns raw GraphNode[]/GraphEdge[] into Cytoscape ElementDefinition[],
// resolving each element's visual class ONCE here (via visualEncoding.ts)
// so every downstream consumer (stylesheet selectors, legend, detail
// panel) reads the same `nodeClass`/`edgeClass` data fields instead of
// re-deriving them.
import type { ElementDefinition } from './cytoscapeSetup';
import { getCorrelationStats, normalizeEdgeClass, normalizeNodeClass } from './visualEncoding';
import type { GraphEdge, GraphNode } from './types';

/** Stable id for an edge — source/target/type triple, since the API never
 * gives edges their own id. Exported so views and the detail panel can
 * agree on the same key a click handler receives. */
export function edgeId(e: Pick<GraphEdge, 'source' | 'target' | 'type'>): string {
  return `${e.source}::${e.target}::${e.type}`;
}

/** log-scale width in px, clamped — same shape as the old GraphCanvas's
 * inline formula, just precomputed once instead of in a style function
 * (Cytoscape style mappers only do linear `mapData`, not log). */
function edgeWidthPx(weight: number | null | undefined): number {
  const w = typeof weight === 'number' && Number.isFinite(weight) ? weight : 1;
  return Math.max(1.4, Math.min(6, 1.4 + Math.log10(Math.abs(w) + 1) * 2));
}

/** Deterministic pseudo-random unit interval from a string id — used to
 * seed fcose's initial node positions so repeated visits to the SAME
 * focus/depth lay out identically instead of reshuffling (spec §3:
 * "layouts must be deterministic enough not to reshuffle on every
 * render"). Not cryptographic — just a stable hash. */
export function seededUnit(id: string): number {
  let h = 2166136261;
  for (let i = 0; i < id.length; i++) {
    h ^= id.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return ((h >>> 0) % 100000) / 100000;
}

export interface BuildElementsOptions {
  /** Node ids to pre-seed with a deterministic position (fcose honours
   * existing positions when `randomize:false`; dagre/concentric ignore
   * them). Pass the container's approximate width/height. */
  seedWidth?: number;
  seedHeight?: number;
}

export function buildElements(nodes: GraphNode[], edges: GraphEdge[], opts: BuildElementsOptions = {}): ElementDefinition[] {
  const w = opts.seedWidth ?? 800;
  const h = opts.seedHeight ?? 600;
  const nodeIds = new Set(nodes.map((n) => n.id));

  const nodeEls: ElementDefinition[] = nodes.map((n) => {
    const nodeClass = normalizeNodeClass(n);
    const angle = seededUnit(n.id) * Math.PI * 2;
    const radius = 0.15 + seededUnit(n.id + '#r') * 0.35;
    return {
      group: 'nodes',
      data: {
        id: n.id,
        label: n.label,
        nodeClass,
        degree: n.degree,
        elementKind: 'node',
      },
      position: {
        x: w / 2 + Math.cos(angle) * radius * w,
        y: h / 2 + Math.sin(angle) * radius * h,
      },
    };
  });

  // Edges whose endpoint isn't in the current node set are dropped rather
  // than left dangling (Cytoscape throws on add() otherwise) — this can
  // legitimately happen when a client-side filter removes a node but not
  // yet the edges touching it; callers should filter edges themselves
  // first, this is a defensive last line.
  const edgeEls: ElementDefinition[] = edges
    .filter((e) => nodeIds.has(e.source) && nodeIds.has(e.target))
    .map((e) => {
      const edgeClass = normalizeEdgeClass(e);
      // Significance is appended to the on-canvas label (not left to
      // colour/opacity alone — visualEncoding.ts's "never colour alone"
      // rule) so it reads at a glance in edgeLabelMode="always" views
      // (pathway/schema/observation) without opening the detail panel.
      const stats = getCorrelationStats(e);
      const label = stats === undefined ? e.label : `${e.label} · ${stats.significant ? 'significant' : 'not significant'}`;
      return {
        group: 'edges',
        data: {
          id: edgeId(e),
          source: e.source,
          target: e.target,
          label,
          type: e.type,
          edgeClass,
          epistemicStatus: e.epistemic_status,
          significant: stats === undefined ? undefined : String(stats.significant),
          widthPx: edgeWidthPx(e.weight),
          elementKind: 'edge',
        },
      };
    });

  return [...nodeEls, ...edgeEls];
}
