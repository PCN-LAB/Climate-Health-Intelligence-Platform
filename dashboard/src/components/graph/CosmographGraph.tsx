import { forwardRef, useImperativeHandle, useMemo, useRef } from 'react';
import { Cosmograph, type CosmographConfig, type CosmographRef } from '@cosmograph/react';
import { edgeId } from './elements';
import { getCosmosStylePreset, type CosmosStyle } from './cosmographPresets';
import { EPISTEMIC_LINE_STYLE, normalizeEdgeClass, normalizeNodeClass, resolveColors } from './visualEncoding';
import type { EdgeClass, GraphEdge, GraphNode } from './types';
import type { NodeClass } from './visualEncoding';

export type SpaceDimensions = 2 | 3;
export type { CosmosStyle };

export interface CosmographGraphHandle {
  /** Same contract as CytoscapeGraphHandle.focusElement — the hook the
   * keyboard element list drives so every element is reachable without a
   * mouse. Cosmograph has no notion of "an element" outside the points/
   * links arrays it was configured with, so this resolves id -> index
   * itself and drives the underlying instance's imperative API. */
  focusElement: (id: string, kind: 'node' | 'edge') => void;
  fit: () => void;
}

interface CosmographGraphProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  dimensions: SpaceDimensions;
  style: CosmosStyle;
  selectedId: string | undefined;
  selectedKind: 'node' | 'edge' | undefined;
  onSelectNode: (id: string) => void;
  onSelectEdge: (id: string, edge: GraphEdge) => void;
  onBackgroundClick: () => void;
  highlightNodeIds?: Set<string>;
  highlightEdgeIds?: Set<string>;
  ariaLabel: string;
}

interface CosmoPoint extends Record<string, unknown> {
  id: string;
  label: string;
  nodeClass: NodeClass;
  degree: number;
}

interface CosmoLink extends Record<string, unknown> {
  source: string;
  target: string;
  type: string;
  edgeClass: EdgeClass;
  weight: number;
  style: 'solid' | 'dashed' | 'dotted';
}

/**
 * Second renderer for the SAME node/edge colour contract (visualEncoding.ts)
 * that CytoscapeGraph.tsx draws, this time via @cosmograph/cosmograph (GPU
 * force layout, WebGL) — the "floating, never quite settles" look. Wired
 * into GraphScreen's tab set (CosmosView.tsx) alongside the Cytoscape
 * views, sharing the same Selection/highlight contract so the shared
 * Sidebar/DetailPanel/FilterBar/KeyboardElementList work unmodified
 * regardless of which renderer is on screen.
 *
 * Cosmograph is CC-BY-NC-4.0 — free to evaluate, a commercial licence is
 * required to ship this in production (licensing@cosmograph.app).
 */
export const CosmographGraph = forwardRef<CosmographGraphHandle, CosmographGraphProps>(function CosmographGraph(
  { nodes, edges, dimensions, style, selectedId, selectedKind, onSelectNode, onSelectEdge, onBackgroundClick, highlightNodeIds, highlightEdgeIds, ariaLabel },
  ref,
) {
  const graphRef = useRef<CosmographRef>(undefined);
  const colors = useMemo(() => resolveColors(), []);

  // Stable id -> array-index maps, kept in refs so the click handlers
  // (bound once via config, not re-bound per render) always see the
  // CURRENT mapping without needing to be in the memoized config's dep
  // list — Cosmograph's index space is just "position in the array we
  // gave it", so this is a plain client-side lookup, no async DB query.
  // rawEdgesByIndex is the ORIGINAL GraphEdge for each links[i] (same
  // order), so a click resolves straight back to the exact edge object —
  // no re-deriving/matching by class needed, and correct even when two
  // edges share source+target+edgeClass.
  const nodeIndexById = useRef(new Map<string, number>());
  const edgeIndexById = useRef(new Map<string, number>());
  const rawEdgesByIndex = useRef<GraphEdge[]>([]);

  const { points, links } = useMemo(() => {
    const nodeIds = new Set(nodes.map((n) => n.id));
    const points: CosmoPoint[] = nodes.map((n) => ({
      id: n.id,
      label: n.label,
      nodeClass: normalizeNodeClass(n),
      degree: n.degree,
    }));
    const filteredEdges = edges.filter((e) => nodeIds.has(e.source) && nodeIds.has(e.target));
    const links: CosmoLink[] = filteredEdges.map((e) => ({
      source: e.source,
      target: e.target,
      type: e.type,
      edgeClass: normalizeEdgeClass(e),
      weight: typeof e.weight === 'number' && Number.isFinite(e.weight) ? e.weight : 1,
      style: EPISTEMIC_LINE_STYLE[e.epistemic_status],
    }));

    nodeIndexById.current = new Map(points.map((p, i) => [p.id, i]));
    edgeIndexById.current = new Map(links.map((l, i) => [edgeId(l), i]));
    rawEdgesByIndex.current = filteredEdges;

    return { points, links };
  }, [nodes, edges]);

  // No periodic re-heat. An earlier version nudged the simulation on an
  // interval to keep it "floating" indefinitely — measured live
  // 2026-09-14: even a small alpha released a real snap-and-settle jolt
  // each cycle (built-up repulsion/collision energy releasing all at
  // once, ~40px of on-screen motion), reported as jittering, not
  // floating. Turning it off entirely — not just smaller — is the fix
  // that's actually reliable: the layout settles once after load
  // (fitViewOnInit) and stays still, same as the Cytoscape views do.

  const selectedNodeIndex = selectedKind === 'node' && selectedId ? nodeIndexById.current.get(selectedId) : undefined;
  const selectedLinkIndex = selectedKind === 'edge' && selectedId ? edgeIndexById.current.get(selectedId) : undefined;

  const stylePreset = useMemo(() => getCosmosStylePreset(style, colors), [style, colors]);

  const config: Partial<CosmographConfig> = useMemo(
    () => ({
      points,
      links,
      pointIdBy: 'id',
      pointLabelBy: 'label',
      pointColorBy: 'nodeClass',
      // Dimming non-highlighted elements during a path trace (mirrors
      // CytoscapeGraph's .chip-dim) is handled by pointGreyoutOpacity /
      // linkGreyoutOpacity below, not by recolouring here — *ByFn only
      // sees the column value (nodeClass), not the point's id, so it has
      // no way to know path membership.
      pointColorByFn: (cls: string) => colors.node[cls as NodeClass] ?? colors.node.Other,
      pointSizeBy: 'degree',
      pointSizeByFn: (degree: number) => 4 + Math.min(10, Math.sqrt(Math.max(degree, 1)) * 2),
      linkSourceBy: 'source',
      linkTargetBy: 'target',
      linkColorBy: 'edgeClass',
      linkColorByFn: (cls: string) => colors.edge[cls as EdgeClass] ?? colors.edge.structural,
      linkWidthBy: 'weight',
      linkWidthByFn: (w: number) => Math.max(1.4, Math.min(6, 1.4 + Math.log10(Math.abs(w) + 1) * 2)),
      linkStyleBy: 'style',
      linkDefaultArrows: true,
      spaceDimensions: dimensions,
      cameraFov: 55,
      enableDrag: true,
      enableSimulationDuringZoom: true,
      // Max-strength collision (was 1) among many closely-linked
      // same-size points was the real source of the long "never quite
      // settles" tail reported live 2026-09-14 — collision resolution
      // among overlapping points keeps nodes jostling for many seconds
      // regardless of simulationDecay, since decay only controls how
      // fast the ENERGY budget depletes, not how many ticks the
      // collision solver needs to unjam a crowd. A much softer value
      // still keeps points from fully overlapping without the jostle.
      simulationCollision: 0.3,
      simulationCollisionPadding: 0,
      fitViewOnInit: true,
      fitViewDelay: 2200,
      fitViewPadding: 0.15,
      // Every "look" knob (background, link/point treatment, physics
      // feel, clustering) comes from the selected style preset — see
      // cosmographPresets.ts. Spread AFTER the fields above so a preset
      // can override any of them, and BEFORE the selection-state fields
      // below so no preset can ever clobber those.
      ...stylePreset,
      selectPointOnClick: false, // we drive selection ourselves (shared Selection contract)
      focusedPointIndex: selectedNodeIndex,
      focusedPointRingColor: colors.focus,
      focusedLinkIndex: selectedLinkIndex,
      // Path-trace highlight: Cosmograph's own "all points/links NOT in
      // this array get greyed out" mechanism — direct equivalent of
      // CytoscapeGraph's .chip-dim/.chip-highlight classes, just native
      // to this renderer instead of hand-rolled CSS classes.
      highlightedPointIndices: highlightNodeIds
        ? points.reduce<number[]>((acc, p, i) => {
            if (highlightNodeIds.has(p.id)) acc.push(i);
            return acc;
          }, [])
        : undefined,
      highlightedLinkIndices: highlightEdgeIds
        ? links.reduce<number[]>((acc, l, i) => {
            if (highlightEdgeIds.has(edgeId(l))) acc.push(i);
            return acc;
          }, [])
        : undefined,
      pointGreyoutOpacity: 0.2, // matches .chip-dim (nodes); only applies while highlightedPointIndices is set
      linkGreyoutOpacity: 0.08, // matches .chip-dim (edges); only applies while highlightedLinkIndices is set
      onPointClick: (index: number) => {
        const p = points[index];
        if (p) onSelectNode(p.id);
      },
      onLinkClick: (index: number) => {
        const l = links[index];
        const raw = rawEdgesByIndex.current[index];
        if (l && raw) onSelectEdge(edgeId(l), raw);
      },
      onBackgroundClick: () => onBackgroundClick(),
    }),
    [points, links, colors, dimensions, stylePreset, highlightNodeIds, highlightEdgeIds, selectedNodeIndex, selectedLinkIndex, onSelectNode, onSelectEdge, onBackgroundClick],
  );

  useImperativeHandle(ref, () => ({
    focusElement(id, kind) {
      if (kind === 'node') {
        const idx = nodeIndexById.current.get(id);
        if (idx === undefined) return;
        graphRef.current?.zoomToPoint(idx, 400, 3, true);
        onSelectNode(id);
      } else {
        const idx = edgeIndexById.current.get(id);
        if (idx === undefined) return;
        const raw = rawEdgesByIndex.current[idx];
        if (raw) onSelectEdge(id, raw);
      }
    },
    fit() {
      graphRef.current?.fitView(300, 0.15);
    },
  }));

  return (
    // backgroundColor is ALSO passed to Cosmograph's own config below (it
    // still drives --cosmograph-text-color's light/dark label contrast
    // correctly), but painting it here too is required, not decorative:
    // @cosmograph/cosmograph@2.5.1's own paint path
    // (_controlBackgroundColor in cosmograph/config/index.js) calls
    // `cosmosElement.style.setProperty("backgroundColor", hex)` —
    // "backgroundColor" is a JS/DOM property name, not a CSS property
    // name, and CSSStyleDeclaration.setProperty silently no-ops on an
    // unrecognized property (confirmed live 2026-09-14: cssText stays
    // empty) — so the library's own background paint is dead code on this
    // version and every style preset renders on a transparent canvas
    // without this.
    <div
      role="application"
      aria-label={ariaLabel}
      className="h-full w-full overflow-hidden rounded"
      style={{ backgroundColor: typeof stylePreset.backgroundColor === 'string' ? stylePreset.backgroundColor : colors.surfaceSunk }}
    >
      {points.length > 0 && <Cosmograph ref={graphRef} {...config} style={{ width: '100%', height: '100%' }} />}
    </div>
  );
});
