// Client-side view filters (edge class / epistemic status / node class /
// min weight) — task requirement 4: "No silent capping anywhere. If a view
// is dense, give the user explicit filter controls ... and always state
// what is currently hidden and why."
//
// This is deliberately separate from the SERVER-side `exclude_edge_types`
// param (api.ts / ExplorerView.tsx), which exists to avoid ever fetching
// the 40-identical-REPORTS-spokes fan in the first place — these filters
// operate on whatever the server already returned, for the axes that
// don't blow up payload size the way REPORTS does.
import { ALL_EDGE_CLASSES, ALL_EPISTEMIC_STATUSES, normalizeEdgeClass, normalizeNodeClass, type NodeClass } from './visualEncoding';
import type { EdgeClass, EpistemicStatus, GraphEdge, GraphNode } from './types';

export interface GraphFilterState {
  edgeClasses: Set<EdgeClass>;
  epistemicStatuses: Set<EpistemicStatus>;
  minWeight: number;
}

export function defaultFilterState(): GraphFilterState {
  return {
    edgeClasses: new Set(ALL_EDGE_CLASSES),
    epistemicStatuses: new Set(ALL_EPISTEMIC_STATUSES),
    minWeight: 0,
  };
}

export interface FilterResult {
  nodes: GraphNode[];
  edges: GraphEdge[];
  hiddenEdges: GraphEdge[];
  hiddenNodeCount: number;
  reasons: string[];
}

/** Applies the filter state, then drops any node left with zero edges IF
 * it wasn't already isolated in the source data (so filtering never turns
 * "hide reporting edges" into "hide the 140 district nodes that only had
 * reporting edges" silently — it's reported as a reason, not just vanished
 * nodes with no explanation). */
export function applyGraphFilters(nodes: GraphNode[], edges: GraphEdge[], state: GraphFilterState): FilterResult {
  const reasons: string[] = [];
  const shownEdges: GraphEdge[] = [];
  const hiddenEdges: GraphEdge[] = [];

  let hiddenByClass = 0;
  let hiddenByEpistemic = 0;
  let hiddenByWeight = 0;

  for (const e of edges) {
    const cls = normalizeEdgeClass(e);
    if (!state.edgeClasses.has(cls)) {
      hiddenEdges.push(e);
      hiddenByClass++;
      continue;
    }
    if (!state.epistemicStatuses.has(e.epistemic_status)) {
      hiddenEdges.push(e);
      hiddenByEpistemic++;
      continue;
    }
    if (state.minWeight > 0 && typeof e.weight === 'number' && e.weight < state.minWeight) {
      hiddenEdges.push(e);
      hiddenByWeight++;
      continue;
    }
    shownEdges.push(e);
  }

  if (hiddenByClass > 0) {
    const hiddenClasses = ALL_EDGE_CLASSES.filter((c) => !state.edgeClasses.has(c));
    reasons.push(`${hiddenByClass} edge${hiddenByClass === 1 ? '' : 's'} hidden — edge class filtered out (${hiddenClasses.join(', ')}).`);
  }
  if (hiddenByEpistemic > 0) {
    const hiddenStatuses = ALL_EPISTEMIC_STATUSES.filter((s) => !state.epistemicStatuses.has(s));
    reasons.push(`${hiddenByEpistemic} edge${hiddenByEpistemic === 1 ? '' : 's'} hidden — epistemic status filtered out (${hiddenStatuses.join(', ')}).`);
  }
  if (hiddenByWeight > 0) {
    reasons.push(`${hiddenByWeight} edge${hiddenByWeight === 1 ? '' : 's'} hidden — weight below ${state.minWeight}.`);
  }

  const touchedIds = new Set<string>();
  for (const e of shownEdges) {
    touchedIds.add(e.source);
    touchedIds.add(e.target);
  }
  // Keep every originally-isolated node (degree 0 in the source data) —
  // only drop nodes that became isolated BECAUSE of this filter, and say so.
  const originallyIsolated = new Set(nodes.filter((n) => n.degree === 0).map((n) => n.id));
  const shownNodes = nodes.filter((n) => touchedIds.has(n.id) || originallyIsolated.has(n.id));
  const droppedByIsolation = nodes.length - shownNodes.length;
  if (droppedByIsolation > 0) {
    reasons.push(`${droppedByIsolation} node${droppedByIsolation === 1 ? '' : 's'} hidden — left with no visible edges after the filters above.`);
  }

  return { nodes: shownNodes, edges: shownEdges, hiddenEdges, hiddenNodeCount: droppedByIsolation, reasons };
}

export function distinctNodeClasses(nodes: GraphNode[]): NodeClass[] {
  const s = new Set<NodeClass>();
  for (const n of nodes) s.add(normalizeNodeClass(n));
  return Array.from(s);
}

export function distinctEdgeClasses(edges: GraphEdge[]): EdgeClass[] {
  const s = new Set<EdgeClass>();
  for (const e of edges) s.add(normalizeEdgeClass(e));
  return Array.from(s);
}
