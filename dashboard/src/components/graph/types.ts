// Types for the /api/graph* endpoints. Mirrors API-CONTRACT.md's "Knowledge
// graph endpoints" section AND docs/KG-VIZ-SPEC.md §2's typing contract.
// Kept local to this directory (not merged into the shared src/api/types.ts)
// because that file is owned by a sibling worker; graph is additive and
// owned entirely here.
//
// IMPORTANT: the LIVE /api/graph endpoint today returns lowercase short
// node types (`category`, `location`, `climate`, ...) and edge `type`
// strings (`REPORTS`, `EXACTMATCH`, ...) with NO `edge_class` field — the
// spec's TitleCase node classes (`SurveillanceCategory`, `ExternalConcept`,
// ...) and `edge_class` (`semantic`/`structural`/`temporal`/`causal`/
// `reporting`) are the CONTRACT the renderer styles by, but a sibling
// worker is still wiring the backend up to emit them everywhere (confirmed
// live 2026-08-20: /api/graph/node/{id} raw lookups already return the
// TitleCase RDF class, e.g. "DiseaseObs", "RankCensoredObservation",
// "Location" — only the *projected* /api/graph endpoint is still
// lowercase). visualEncoding.ts's `normalizeNodeClass`/`normalizeEdgeClass`
// bridge both shapes into ONE contract so the renderer never special-cases
// which endpoint an element came from.

export type EpistemicStatus = 'observed' | 'asserted' | 'hypothesized';

export type EdgeClass = 'semantic' | 'structural' | 'temporal' | 'causal' | 'reporting';

/** Every concept-node type the projection can return, PLUS the raw RDF
 * class names returned by /api/graph/node/{id} drill-down and the
 * TitleCase names the spec's §2 contract names directly. `string` fallback
 * keeps this forward-compatible with node kinds the backend adds later. */
export type GraphNodeType =
  | 'location'
  | 'category'
  | 'climate'
  | 'organisation'
  | 'vector'
  | 'hazard'
  | 'environmental_hazard'
  | 'external_concept'
  | 'observation'
  | (string & {});

export interface GraphNode {
  id: string;
  label: string;
  type: GraphNodeType;
  degree: number;
  attrs: Record<string, unknown>;
  /** Present on schema-view nodes once /api/graph/schema is live. */
  edge_class?: never;
}

export interface GraphEdge {
  source: string;
  target: string;
  type: string;
  label: string;
  weight?: number | null;
  evidence?: string;
  epistemic_status: EpistemicStatus;
  /** Not present on the live /api/graph endpoint yet — derived client-side
   * by `normalizeEdgeClass` from `type` when absent. */
  edge_class?: EdgeClass;
  attrs?: Record<string, unknown>;
}

// Stable (same reference forever) empty node/edge arrays for views that
// fall back to `query.data?.nodes ?? []` while a query is loading/erroring.
// `?? []` inline creates a NEW array every render, which — fed into
// `useEffect(() => onNodesInViewChange(nodes), [nodes])` — retriggers the
// effect every render, which calls the parent's setState, which re-renders
// this component, which produces a new `[]` again: an infinite tight loop
// ("Maximum update depth exceeded"), reproduced live in SchemaView (its
// endpoint's cold build is slow enough to make the loop visible) but
// latent in every view built on the same fallback pattern
// (PathwayView/ObservationView). A module-level constant reference fixes
// it at the root instead of patching each view's effect deps.
export const EMPTY_NODES: GraphNode[] = [];
export const EMPTY_EDGES: GraphEdge[] = [];

export interface GraphStats {
  entities: number;
  relations: number;
  avg_degree: number;
  density: number;
}

export interface GraphResponse {
  nodes: GraphNode[];
  edges: GraphEdge[];
  stats: GraphStats;
  truncated?: boolean;
  message?: string;
}

export interface GraphEntityTypeCount {
  id: string;
  label: string;
  count: number;
}

export interface GraphRelationTypeCount {
  id: string;
  label: string;
  count: number;
}

export interface GraphMetaResponse {
  entity_types: GraphEntityTypeCount[];
  relation_types: GraphRelationTypeCount[];
  total_entities: number;
  total_relations: number;
  store: { open_seconds: number; triples: number };
}

export interface GraphSearchItem {
  id: string;
  label: string;
  type: GraphNodeType;
  degree: number;
}

export interface GraphSearchResponse {
  items: GraphSearchItem[];
}

export interface DoidEnvoMapping {
  predicate: string;
  id: string;
  label: string;
}

export interface NeighbourByRelation {
  relation: string;
  count: number;
}

/** GET /api/graph/node/{id}. Concept ids (cat:/loc:/climate:/system:/
 * vector:/hazard:) return the typed fields below; a raw graph-store local
 * path (obs/, rc/, gap/, Location/, or any other id) instead returns an
 * open-ended predicate map from a live lookup — `raw`-shaped extra keys
 * carry that passthrough so the detail panel can render it generically. */
export interface GraphNodeDetail {
  id: string;
  label?: string;
  type?: GraphNodeType;
  degree?: number;
  attrs?: Record<string, unknown>;
  doid_envo_mappings?: DoidEnvoMapping[];
  neighbours_by_relation?: NeighbourByRelation[];
  provenance?: Record<string, unknown>;
  value_status?: 'reported' | 'zero' | 'not_reported' | 'rank_censored';
  upper_bound?: number | null;
  censoring_rank?: number | null;
  [key: string]: unknown;
}

export interface GraphPathResponse {
  found: boolean;
  nodes: GraphNode[];
  edges: GraphEdge[];
  hops?: number;
  total_cost?: number;
  reason?: string;
}

export interface GraphApiProblem {
  title: string;
  status: number;
  detail?: string;
}

/** Result wrapper used for the three views backed by endpoints a sibling
 * worker is still building (/schema, /pathway, /observation/...). Lets a
 * view distinguish "endpoint not deployed yet" (degrade gracefully, keep
 * polling) from "endpoint deployed but genuinely erroring" (show the real
 * error) without throwing away the difference. */
export type ViewFetchState<T> =
  | { kind: 'loading' }
  | { kind: 'not_implemented'; path: string }
  | { kind: 'error'; message: string }
  | { kind: 'ok'; data: T };
