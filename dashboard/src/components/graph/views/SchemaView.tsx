import { useEffect, useMemo, useState } from 'react';
import { GraphApiError, useGraphQuery, useSchemaGraph } from '../api';
import { GraphViewCard } from '../GraphViewCard';
import type { LayoutName } from '../CytoscapeGraph';
import { normalizeEdgeClass } from '../visualEncoding';
import type { Selection } from '../DetailPanel';
import { EMPTY_EDGES, EMPTY_NODES, type GraphEdge, type GraphNode } from '../types';

interface SchemaViewProps {
  selection: Selection;
  onSelectNode: (id: string) => void;
  onSelectEdge: (id: string, edge: GraphEdge) => void;
  onClearSelection: () => void;
  onNodesInViewChange: (nodes: GraphNode[]) => void;
}

/**
 * KG-VIZ-SPEC §4.1 — the TBox: classes, subClassOf, domain/range, and the
 * SKOS bridge to DOID/ENVO. "Small and dense with meaning; this is the
 * view that proves the ontology is right."
 *
 * `/api/graph/schema` is being built by a sibling worker concurrently with
 * this task (confirmed 404 live as of 2026-08-20). Rather than block on it
 * or fabricate a fake class hierarchy (which would actively undermine the
 * "proves the ontology is right" purpose), this degrades to a REAL,
 * already-live subset: the SKOS bridge edges (`EXACTMATCH`/`CLOSEMATCH`/
 * `NARROWMATCH`/`BROADMATCH`/`RELATEDMATCH`) already present in the
 * domain-overview `/api/graph` (no focus) response, clearly labelled as a
 * partial preview — and polls every 20s so it upgrades to the full TBox
 * automatically the moment the endpoint ships, no reload needed.
 */
export function SchemaView({ selection, onSelectNode, onSelectEdge, onClearSelection, onNodesInViewChange }: SchemaViewProps) {
  // fcose, not dagre. The TBox contains ~33 disjoint SKOS pairs (a chip: term and the
  // DOID/ENVO term it maps to, connected to nothing else). dagre lays disconnected
  // components out side by side, producing a ~6000px-wide strip that fit-to-bounds then
  // zooms down to two unreadable rows of dots. fcose packs components instead.
  const [layout, setLayout] = useState<LayoutName>('fcose');
  const schemaQ = useSchemaGraph();
  const overviewQ = useGraphQuery({});

  const notImplemented = schemaQ.error instanceof GraphApiError && schemaQ.error.status === 404;
  const realErr = schemaQ.isError && !notImplemented;

  const fallback = useMemo(() => {
    if (!overviewQ.data) return { nodes: EMPTY_NODES, edges: EMPTY_EDGES };
    const skosEdges = overviewQ.data.edges.filter((e) => normalizeEdgeClass(e) === 'semantic');
    const ids = new Set<string>();
    for (const e of skosEdges) {
      ids.add(e.source);
      ids.add(e.target);
    }
    const nodes = overviewQ.data.nodes.filter((n) => ids.has(n.id));
    return { nodes, edges: skosEdges };
  }, [overviewQ.data]);

  const usingFallback = notImplemented;
  const nodes = usingFallback ? fallback.nodes : (schemaQ.data?.nodes ?? EMPTY_NODES);
  const edges = usingFallback ? fallback.edges : (schemaQ.data?.edges ?? EMPTY_EDGES);

  useEffect(() => {
    onNodesInViewChange(nodes);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes]);

  return (
    <GraphViewCard
      title="Schema / ontology"
      description={
        usingFallback ? (
          <span className="text-risk-med">
            /api/graph/schema not deployed yet (polling every 20s) — showing the live SKOS bridge
            (DOID/ENVO alignment) only, from /api/graph's domain overview. subClassOf/domain/range
            aren't in that projection, so they're absent here until the dedicated endpoint ships.
          </span>
        ) : (
          'The TBox: classes, subClassOf, domain/range, and the SKOS bridge out to DOID/ENVO.'
        )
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
      ariaLabel="Schema view: ontology classes and the SKOS bridge to DOID and ENVO"
      isLoading={schemaQ.isLoading || (usingFallback && overviewQ.isLoading)}
      loadingLabel="Loading schema…"
      errorNode={
        realErr ? (
          <p className="text-body text-risk-high">/api/graph/schema errored: {(schemaQ.error as GraphApiError).message}</p>
        ) : usingFallback && overviewQ.isError ? (
          <p className="text-body text-risk-high">Fallback /api/graph also failed — is the backend running on :8000?</p>
        ) : undefined
      }
    />
  );
}
