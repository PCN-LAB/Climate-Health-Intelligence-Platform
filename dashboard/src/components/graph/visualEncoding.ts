// THE style contract (KG-VIZ-SPEC.md §2/§3): one visual language, driven
// entirely by data (`type`/`attrs` on nodes, `type`/`edge_class`/
// `epistemic_status` on edges) — no per-view special-casing. Every other
// file in this directory (CytoscapeGraph, Legend, DetailPanel, all four
// views) imports its shape/colour answers from HERE and only here.
//
// Colour is NEVER the only signal (accessibility requirement, 50+
// audience): every node class gets its own Cytoscape SHAPE, and colour is
// layered on top, grouped by semantic family (schema=grey, core
// ontology=green, mechanism=risk-red/amber/teal, who/how=navy, data
// states=accent/grey-with-marker). Every edge class gets its own colour;
// epistemic_status is carried by line STYLE (solid/dashed/dotted), never
// colour alone either — so a colourblind or greyscale-printed view of this
// screen still distinguishes every class.
//
// Only tokens already present (and contrast-audited) in
// src/styles/tokens.css are used — no new colour pairs introduced, so
// `node scripts/contrast-audit.mjs` stays green untouched.
import type { GraphEdge, GraphNode, EdgeClass, EpistemicStatus } from './types';

export type NodeClass =
  | 'Class'
  | 'Property'
  | 'SurveillanceCategory'
  | 'ExternalConcept'
  | 'Location'
  | 'EpiWeek'
  | 'ClimateVariable'
  | 'HazardEvent'
  | 'VectorMeasure'
  | 'SurveillanceSystem'
  | 'Procedure'
  | 'Observation'
  | 'ReportingGap'
  | 'RankCensoredObservation'
  | 'Other';

export interface NodeVisual {
  nodeClass: NodeClass;
  label: string;
  /** Cytoscape core shape keyword. */
  shape: string;
  /** CSS colour token name (without --color- prefix) used as the fill. */
  colorToken: string;
  /** Glyph shown inside the node AND in the legend swatch — the
   * colour-independent signal. */
  glyph: string;
  /** True for ReportingGap / RankCensoredObservation — spec §5: these must
   * never read as a value, let alone zero. Rendered with a dashed/hatched
   * border and a text badge, never a plain filled shape. */
  isNotAValue: boolean;
}

const NODE_VISUALS: Record<NodeClass, NodeVisual> = {
  Class: { nodeClass: 'Class', label: 'Class (TBox)', shape: 'round-rectangle', colorToken: 'ink-2', glyph: 'C', isNotAValue: false },
  Property: { nodeClass: 'Property', label: 'Property (TBox)', shape: 'round-rectangle', colorToken: 'ink-muted', glyph: 'P', isNotAValue: false },
  SurveillanceCategory: { nodeClass: 'SurveillanceCategory', label: 'Surveillance category', shape: 'ellipse', colorToken: 'accent', glyph: '●', isNotAValue: false },
  ExternalConcept: { nodeClass: 'ExternalConcept', label: 'External concept (DOID/ENVO)', shape: 'hexagon', colorToken: 'muted', glyph: '↗', isNotAValue: false },
  Location: { nodeClass: 'Location', label: 'Location (district/province)', shape: 'pentagon', colorToken: 'risk-med', glyph: '▲', isNotAValue: false },
  EpiWeek: { nodeClass: 'EpiWeek', label: 'Epi-week', shape: 'round-rectangle', colorToken: 'accent-light', glyph: '▤', isNotAValue: false },
  ClimateVariable: { nodeClass: 'ClimateVariable', label: 'Climate variable', shape: 'diamond', colorToken: 'risk-med-fill', glyph: '☁', isNotAValue: false },
  HazardEvent: { nodeClass: 'HazardEvent', label: 'Hazard event', shape: 'triangle', colorToken: 'risk-high', glyph: '⚠', isNotAValue: false },
  VectorMeasure: { nodeClass: 'VectorMeasure', label: 'Vector measure', shape: 'star', colorToken: 'risk-low', glyph: '✱', isNotAValue: false },
  SurveillanceSystem: { nodeClass: 'SurveillanceSystem', label: 'Surveillance system', shape: 'barrel', colorToken: 'surface-navy-2', glyph: '⚙', isNotAValue: false },
  Procedure: { nodeClass: 'Procedure', label: 'Procedure', shape: 'rhomboid', colorToken: 'surface-navy', glyph: '§', isNotAValue: false },
  Observation: { nodeClass: 'Observation', label: 'Observation (single fact)', shape: 'ellipse', colorToken: 'accent-ink', glyph: '○', isNotAValue: false },
  ReportingGap: { nodeClass: 'ReportingGap', label: 'Reporting gap — NOT a zero', shape: 'octagon', colorToken: 'muted', glyph: '⊘', isNotAValue: true },
  RankCensoredObservation: { nodeClass: 'RankCensoredObservation', label: 'Rank-censored — true value unknown', shape: 'octagon', colorToken: 'risk-med', glyph: '≥', isNotAValue: true },
  Other: { nodeClass: 'Other', label: 'Other', shape: 'ellipse', colorToken: 'ink-muted', glyph: '•', isNotAValue: false },
};

export function getNodeVisual(nodeClass: NodeClass): NodeVisual {
  return NODE_VISUALS[nodeClass] ?? NODE_VISUALS.Other;
}

export const ALL_NODE_CLASSES = Object.keys(NODE_VISUALS) as NodeClass[];

/** Bridges BOTH shapes the backend currently returns — the lowercase short
 * `type` strings from the live, already-shipped `/api/graph*` projection
 * AND the TitleCase raw-RDF-class strings from `/api/graph/node/{id}`
 * drill-down / whatever `/api/graph/schema`|`/pathway`|`/observation`
 * settle on — into ONE contract. Falls back to id-prefix heuristics
 * (`cat:`, `loc:`, `gap/`, `rc/`, `obs/`, ...) when `type` alone is
 * ambiguous, since that's the one part of the shape that's been stable
 * across every live response observed 2026-08-20. */
export function normalizeNodeClass(node: Pick<GraphNode, 'id' | 'type' | 'attrs'>): NodeClass {
  const t = String(node.type ?? '');
  const attrs = node.attrs ?? {};
  const id = node.id ?? '';

  // Live /api/graph projection (lowercase short types).
  switch (t) {
    case 'category':
      return 'SurveillanceCategory';
    case 'location':
      return 'Location';
    case 'climate':
      return 'ClimateVariable';
    case 'organisation':
      return 'SurveillanceSystem';
    case 'vector':
      return 'VectorMeasure';
    case 'hazard':
    case 'environmental_hazard':
      return 'HazardEvent';
    case 'external_concept':
      return 'ExternalConcept';
    case 'observation': {
      const vs = attrs.value_status as string | undefined;
      if (vs === 'rank_censored') return 'RankCensoredObservation';
      if (vs === 'not_reported') return 'ReportingGap';
      return 'Observation';
    }
  }

  // Raw-RDF-class TitleCase (drill-down / schema-shaped responses).
  if (t === 'Location') return 'Location';
  if (t === 'EpiWeek') return 'EpiWeek';
  if (t === 'ClimateVariable') return 'ClimateVariable';
  if (t === 'SurveillanceSystem') return 'SurveillanceSystem';
  if (t === 'VectorMeasure') return 'VectorMeasure';
  if (t === 'SurveillanceCategory') return 'SurveillanceCategory';
  if (t === 'Procedure' || t === 'chip:Procedure') return 'Procedure';
  if (/Category$/.test(t) || t === 'SurveillanceCategory') return 'SurveillanceCategory';
  if (t === 'ReportingGap') return 'ReportingGap';
  if (t === 'RankCensoredObservation') return 'RankCensoredObservation';
  if (/Obs$/.test(t) || t === 'Observation' || t === 'sosa:Observation') return 'Observation';
  if (/HazardEvent$/.test(t) || t === 'HazardEvent') return 'HazardEvent';
  if (t === 'ExternalConcept') return 'ExternalConcept';
  if (t === 'Class' || t === 'owl:Class' || t === 'rdfs:Class') return 'Class';
  if (/Property$/.test(t) || t === 'owl:ObjectProperty' || t === 'owl:DatatypeProperty') return 'Property';

  // id-prefix fallback — the one thing every response shape agrees on.
  if (id.startsWith('doid:') || id.startsWith('envo:') || id.startsWith('pato:')) return 'ExternalConcept';
  if (id.startsWith('loc:') || /^Location\//.test(id)) return 'Location';
  if (id.startsWith('cat:')) return 'SurveillanceCategory';
  if (id.startsWith('climate:')) return 'ClimateVariable';
  if (id.startsWith('system:')) return 'SurveillanceSystem';
  if (id.startsWith('vector:')) return 'VectorMeasure';
  if (id.startsWith('hazard:')) return 'HazardEvent';
  if (id.startsWith('week:') || /^EpiWeek\//.test(id)) return 'EpiWeek';
  if (id.startsWith('gap/') || id.startsWith('gap:')) return 'ReportingGap';
  if (id.startsWith('rc/') || id.startsWith('rc:')) return 'RankCensoredObservation';
  if (id.startsWith('obs/') || id.startsWith('obs:')) return 'Observation';

  return 'Other';
}

// ---- Edge classes -------------------------------------------------------

export interface EdgeClassVisual {
  edgeClass: EdgeClass;
  label: string;
  colorToken: string;
}

const EDGE_CLASS_VISUALS: Record<EdgeClass, EdgeClassVisual> = {
  semantic: { edgeClass: 'semantic', label: 'Semantic (SKOS / subClassOf)', colorToken: 'accent' },
  structural: { edgeClass: 'structural', label: 'Structural (SOSA observation pattern)', colorToken: 'ink-muted' },
  temporal: { edgeClass: 'temporal', label: 'Temporal (epi-week spine)', colorToken: 'accent-light' },
  causal: { edgeClass: 'causal', label: 'Causal / mechanistic', colorToken: 'risk-high' },
  reporting: { edgeClass: 'reporting', label: 'Reporting (bulk REPORTS/MEASURES)', colorToken: 'muted' },
};

export function getEdgeClassVisual(edgeClass: EdgeClass): EdgeClassVisual {
  return EDGE_CLASS_VISUALS[edgeClass] ?? EDGE_CLASS_VISUALS.structural;
}

export const ALL_EDGE_CLASSES: EdgeClass[] = ['semantic', 'structural', 'temporal', 'causal', 'reporting'];

// NOTE: the live backend is NOT consistent about SCREAMING_SNAKE vs
// SCREAMINGNOUNDERSCORE vs camelCase across its own endpoints — confirmed
// 2026-08-20 against the (now-live) /api/graph/schema: `SUBCLASS_OF` and
// `SUBPROPERTY_OF` carry underscores, but `EXACTMATCH`/`CLOSEMATCH`/
// `NARROWMATCH`/`BROADMATCH`/`RELATEDMATCH` and the projected `/api/graph`
// endpoint's `DOMAIN`/`RANGE` don't. Every variant actually observed live
// is listed explicitly rather than guessed from the spec prose alone.
const REPORTING_TYPES = new Set(['REPORTS', 'MEASURES', 'OBSERVED_IN', 'REPORTS_FOR']);
const SEMANTIC_TYPES = new Set([
  'EXACTMATCH',
  'CLOSEMATCH',
  'NARROWMATCH',
  'BROADMATCH',
  'RELATEDMATCH',
  'exactMatch',
  'closeMatch',
  'narrowMatch',
  'broadMatch',
  'relatedMatch',
  'SUBCLASSOF',
  'SUBCLASS_OF',
  'subClassOf',
  'DOMAIN',
  'domain',
  'RANGE',
  'range',
  'SUBPROPERTYOF',
  'SUBPROPERTY_OF',
  'subPropertyOf',
]);
const TEMPORAL_TYPES = new Set(['precedes', 'PRECEDES']);
const CAUSAL_TYPES = new Set(['INCREASES', 'ENABLES', 'CORRELATES_WITH', 'DECREASES']);

/** Same bridging job as normalizeNodeClass, for edges: prefers a real
 * `edge_class` field the moment the backend sends one, falls back to a
 * `type` lookup table built directly from KG-VIZ-SPEC.md §2's edge-class
 * definitions otherwise. */
export function normalizeEdgeClass(edge: Pick<GraphEdge, 'type' | 'edge_class'>): EdgeClass {
  if (edge.edge_class) return edge.edge_class;
  const t = edge.type;
  if (REPORTING_TYPES.has(t)) return 'reporting';
  if (SEMANTIC_TYPES.has(t)) return 'semantic';
  if (TEMPORAL_TYPES.has(t)) return 'temporal';
  if (CAUSAL_TYPES.has(t)) return 'causal';
  if (t === 'MONITORS') return 'structural';
  return 'structural';
}

// ---- Epistemic status -> line style -------------------------------------

/** Spec §2/§3: solid = observed, dashed = hypothesized, dotted = asserted.
 * Cytoscape's native `line-style` keyword (not a hand-rolled dasharray). */
export const EPISTEMIC_LINE_STYLE: Record<EpistemicStatus, 'solid' | 'dashed' | 'dotted'> = {
  observed: 'solid',
  hypothesized: 'dashed',
  asserted: 'dotted',
};

export const EPISTEMIC_LABEL: Record<EpistemicStatus, string> = {
  observed: 'Observed — measured directly (real counts/readings)',
  asserted: 'Asserted — ontology/schema relationship, not a measurement',
  hypothesized: 'Hypothesized — mechanistic or statistical, not directly measured',
};

export const ALL_EPISTEMIC_STATUSES: EpistemicStatus[] = ['observed', 'hypothesized', 'asserted'];

// ---- Statistical significance (CORRELATES_WITH edges only) --------------
//
// Only the two flagship CORRELATES_WITH edges (precip/temp -> dengue) carry
// this today — real censoring-aware MLE + cluster bootstrap, computed
// offline by pipeline/analysis/compute_pathway_edge_weights.py and attached
// as `attrs` by backend/app/modules/graph/service.py's
// `_correlates_with_edge` (see docs/CAUSAL-CHAIN-GENERALIZATION.md Part
// B.5 step 1). `undefined` here means "no test was computed for this
// edge" (every mechanistic edge, or a CORRELATES_WITH edge that predates
// this) — deliberately distinct from `significant: false`, which means
// "tested, and the 95% CI included zero." Centralized here (not
// re-derived per-file) so elements.ts, DetailPanel.tsx and Legend.tsx
// can't drift on what the underlying attrs keys are called.

export interface CorrelationStats {
  significant: boolean;
  beta1: number;
  ci95: [number, number];
  pDisplay: string;
  nExact: number;
  nCensored: number;
  nDistricts: number;
  method: string;
}

export function getCorrelationStats(edge: Pick<GraphEdge, 'type' | 'attrs'>): CorrelationStats | undefined {
  if (edge.type !== 'CORRELATES_WITH') return undefined;
  const a = edge.attrs ?? {};
  const sig = a['significant_at_0.05'];
  const beta1 = a['beta1_standardized'];
  const ci = a['ci95'];
  if (typeof sig !== 'boolean' || typeof beta1 !== 'number' || !Array.isArray(ci) || ci.length !== 2) return undefined;
  const p = a['p_bootstrap'];
  return {
    significant: sig,
    beta1,
    ci95: [Number(ci[0]), Number(ci[1])],
    pDisplay: typeof p === 'string' ? p : typeof p === 'number' ? `= ${p}` : 'unknown',
    nExact: Number(a['n_exact'] ?? NaN),
    nCensored: Number(a['n_censored'] ?? NaN),
    nDistricts: Number(a['n_districts'] ?? NaN),
    method: typeof a['method'] === 'string' ? (a['method'] as string) : '',
  };
}

export const SIGNIFICANCE_LABEL: Record<'true' | 'false', string> = {
  true: 'Statistically significant — 95% cluster-bootstrap CI excludes zero',
  false: 'Tested and NOT statistically significant — 95% cluster-bootstrap CI includes zero',
};

// ---- Reading CSS custom properties (theme tokens) into real colours -----

/** `--color-accent: 26 127 79` (space-separated triplet, tokens.css's own
 * convention) -> `rgb(26, 127, 79)`. Cytoscape's style engine does not
 * understand Tailwind's `rgb(var(--x) / <alpha>)` trick, so every colour
 * used in the stylesheet must be resolved to a literal rgb()/hex string at
 * build time — hence reading getComputedStyle and rebuilding on theme
 * change (task requirement) rather than pointing at the CSS variable name
 * directly. */
export function readColorToken(root: HTMLElement, token: string): string {
  const raw = getComputedStyle(root).getPropertyValue(`--color-${token}`).trim();
  if (!raw) return '#888888';
  const parts = raw.split(/\s+/).map(Number);
  if (parts.length === 3 && parts.every((n) => !Number.isNaN(n))) {
    return `rgb(${parts[0]}, ${parts[1]}, ${parts[2]})`;
  }
  return raw;
}

export interface ResolvedColors {
  node: Record<NodeClass, string>;
  edge: Record<EdgeClass, string>;
  surface: string;
  surfaceSunk: string;
  ink: string;
  inkMuted: string;
  border: string;
  focus: string;
  white: string;
}

export function resolveColors(root: HTMLElement = document.documentElement): ResolvedColors {
  const node = {} as Record<NodeClass, string>;
  for (const cls of ALL_NODE_CLASSES) node[cls] = readColorToken(root, NODE_VISUALS[cls].colorToken);
  const edge = {} as Record<EdgeClass, string>;
  for (const cls of ALL_EDGE_CLASSES) edge[cls] = readColorToken(root, EDGE_CLASS_VISUALS[cls].colorToken);
  return {
    node,
    edge,
    surface: readColorToken(root, 'surface'),
    surfaceSunk: readColorToken(root, 'surface-sunk'),
    ink: readColorToken(root, 'ink'),
    inkMuted: readColorToken(root, 'ink-muted'),
    border: readColorToken(root, 'border'),
    focus: readColorToken(root, 'focus'),
    white: '#ffffff',
  };
}
