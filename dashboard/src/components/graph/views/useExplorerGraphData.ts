// Shared fetch/filter/path-union logic for any view that free-traverses
// from a focus node (KG-VIZ-SPEC §4.4) — currently ExplorerView (Cytoscape)
// and CosmosView (cosmograph). Both want the exact same data pipeline and
// only differ in how they render the result, so the pipeline lives here
// once instead of drifting between two copies.
import { useEffect, useMemo } from 'react';
import { useGraphQuery } from '../api';
import { edgeId } from '../elements';
import { applyGraphFilters, type GraphFilterState } from '../filters';
import type { GraphNode, GraphPathResponse, GraphStats } from '../types';

const REPORTING_RAW_TYPES = 'REPORTS'; // spec §4.4: default the explorer to exclude_edge_types=REPORTS

export function useExplorerGraphData({
  focusId,
  depth,
  filterState,
  pathResult,
  onStatsChange,
  onNodesInViewChange,
}: {
  focusId: string;
  depth: number;
  filterState: GraphFilterState;
  pathResult: GraphPathResponse | undefined;
  onStatsChange: (s: GraphStats | undefined) => void;
  onNodesInViewChange: (nodes: GraphNode[]) => void;
}) {
  const reportingHidden = !filterState.edgeClasses.has('reporting');
  const graphQ = useGraphQuery({
    focus: focusId,
    depth,
    exclude_edge_types: reportingHidden ? REPORTING_RAW_TYPES : undefined,
  });

  const fetchedNodes = graphQ.data?.nodes ?? [];
  const fetchedEdges = graphQ.data?.edges ?? [];

  // Union in the traced-path's nodes/edges so "trace strongest path"
  // always renders even when the path leaves the current focus/depth
  // neighbourhood (task requirement 5).
  const { nodes: unionNodes, edges: unionEdges } = useMemo(() => {
    if (!pathResult?.found) return { nodes: fetchedNodes, edges: fetchedEdges };
    const nodeMap = new Map(fetchedNodes.map((n) => [n.id, n]));
    for (const n of pathResult.nodes) if (!nodeMap.has(n.id)) nodeMap.set(n.id, n);
    const edgeMap = new Map(fetchedEdges.map((e) => [edgeId(e), e]));
    for (const e of pathResult.edges) if (!edgeMap.has(edgeId(e))) edgeMap.set(edgeId(e), e);
    return { nodes: Array.from(nodeMap.values()), edges: Array.from(edgeMap.values()) };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fetchedNodes, fetchedEdges, pathResult]);

  const filtered = useMemo(() => applyGraphFilters(unionNodes, unionEdges, filterState), [unionNodes, unionEdges, filterState]);

  const maxWeight = useMemo(() => {
    let m = 1;
    for (const e of unionEdges) if (typeof e.weight === 'number' && e.weight > m) m = e.weight;
    return Math.ceil(m);
  }, [unionEdges]);

  const highlight = useMemo(() => {
    if (!pathResult?.found) return undefined;
    return {
      nodeIds: new Set(pathResult.nodes.map((n) => n.id)),
      edgeIds: new Set(pathResult.edges.map((e) => edgeId(e))),
    };
  }, [pathResult]);

  // Report side-channel data up (stats tile + sidebar's "nodes currently on
  // screen" for the detail panel) via effects, not during render.
  useEffect(() => {
    onStatsChange(graphQ.data?.stats);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graphQ.data?.stats]);
  useEffect(() => {
    onNodesInViewChange(filtered.nodes);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filtered.nodes]);

  return { graphQ, unionNodes, unionEdges, filtered, maxWeight, highlight, reportingHidden };
}
