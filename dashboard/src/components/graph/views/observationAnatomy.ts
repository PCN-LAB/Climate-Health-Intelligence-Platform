// Client-side fallback for the Observation-anatomy view: explodes ONE
// individual's raw predicate map (already live via /api/graph/node/{id} —
// confirmed 2026-08-20) into the SOSA-shaped star graph KG-VIZ-SPEC §4.3
// asks for, so the view works TODAY even though the dedicated
// /api/graph/observation/{id} endpoint 404s (sibling worker in progress).
// Every node here is a REAL individual reachable by its own further
// /api/graph/node/{id} lookup (Location/EpiWeek use the raw local path;
// category/system use the documented cat:/system: concept-id convention)
// — nothing in this graph is fabricated, only assembled client-side from
// live per-attribute data.
import type { GraphEdge, GraphNode, GraphNodeDetail } from '../types';

function localPath(iri: string): string {
  const i = iri.indexOf('/ns/');
  return i >= 0 ? iri.slice(i + 4) : iri;
}

/** "ViralHepatitisBCDComposite" -> "viral-hepatitis-b-c-d-composite"
 * (best-effort TitleCase -> kebab-case; the canonical slug lives in a
 * pipeline join table this client can't see, so a guessed id may 404 on
 * further drill-down — the detail panel degrades gracefully when it does). */
function slug(name: string): string {
  return name
    .replace(/([a-z0-9])([A-Z])/g, '$1-$2')
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1-$2')
    .toLowerCase();
}

export interface ObservationAnatomy {
  nodes: GraphNode[];
  edges: GraphEdge[];
  centralId: string;
}

const REL_LABEL: Record<string, string> = {
  hasFeatureOfInterest: 'at location',
  observedProperty: 'observes property',
  gapCategory: 'observes property',
  phenomenonTime: 'during epi-week',
  gapEpiWeek: 'during epi-week',
  madeBySensor: 'reported by system',
  gapSourceSystem: 'reported by system',
  usedProcedure: 'used procedure',
};

/** Builds the star graph for one raw drill-down id. `centralType` should
 * be the `type` field the raw lookup returned (`DiseaseObs`,
 * `RankCensoredObservation`, `ReportingGap`, ...). */
export function buildObservationAnatomy(id: string, detail: GraphNodeDetail): ObservationAnatomy {
  const attrs = (detail.attrs ?? {}) as Record<string, string>;
  const centralType = String(detail.type ?? 'DiseaseObs');
  const central: GraphNode = {
    id,
    label: detail.label ?? id,
    type: centralType,
    degree: detail.degree ?? 0,
    attrs: detail.attrs ?? {},
  };

  const nodes: GraphNode[] = [central];
  const edges: GraphEdge[] = [];

  function addSatellite(predicate: string, rawValue: string | undefined, idFn: (localName: string) => string, labelFn?: (localName: string) => string, satType = 'Location') {
    if (!rawValue) return;
    const lp = localPath(rawValue);
    const parts = lp.split('/');
    const localName = parts[parts.length - 1];
    const satId = idFn(lp);
    if (!nodes.some((n) => n.id === satId)) {
      nodes.push({
        id: satId,
        label: labelFn ? labelFn(localName) : localName,
        type: satType,
        degree: 0,
        attrs: {},
      });
    }
    edges.push({
      source: id,
      target: satId,
      type: predicate,
      label: REL_LABEL[predicate] ?? predicate,
      epistemic_status: 'observed',
      edge_class: 'structural',
    });
  }

  addSatellite('hasFeatureOfInterest', attrs.hasFeatureOfInterest, (lp) => lp, undefined, 'Location');
  addSatellite('observedProperty', attrs.observedProperty, (lp) => `cat:${slug(lp)}`, (n) => n, 'SurveillanceCategory');
  addSatellite('gapCategory', attrs.gapCategory, (lp) => `cat:${slug(lp)}`, (n) => n, 'SurveillanceCategory');
  addSatellite('phenomenonTime', attrs.phenomenonTime, (lp) => lp, (n) => n.replace('EpiWeek/', ''), 'EpiWeek');
  addSatellite('gapEpiWeek', attrs.gapEpiWeek, (lp) => lp, (n) => n.replace('EpiWeek/', ''), 'EpiWeek');
  addSatellite('madeBySensor', attrs.madeBySensor, (lp) => `system:${lp}`, (n) => n, 'SurveillanceSystem');
  addSatellite('gapSourceSystem', attrs.gapSourceSystem, (lp) => `system:${lp}`, (n) => n, 'SurveillanceSystem');
  addSatellite('usedProcedure', attrs.usedProcedure, (lp) => lp, undefined, 'Procedure');

  // Result / not-a-value satellite — spec §5: a gap or rank-censored fact
  // must never render as though it were a real zero.
  if (attrs.hasResult !== undefined) {
    const resultId = `${id}#result`;
    nodes.push({ id: resultId, label: `Result: ${attrs.hasResult}`, type: 'observation', degree: 0, attrs: { hasResult: attrs.hasResult } });
    edges.push({ source: id, target: resultId, type: 'hasResult', label: 'result', epistemic_status: 'observed', edge_class: 'structural' });
  } else if (centralType === 'RankCensoredObservation') {
    const markId = `${id}#censored`;
    nodes.push({
      id: markId,
      label: `⊘ Not a value — true count ≤ ${attrs.upperBound ?? '?'} (rank ${attrs.censoringRank ?? '?'})`,
      type: 'observation',
      degree: 0,
      attrs: { value_status: 'rank_censored', upper_bound: attrs.upperBound, censoring_rank: attrs.censoringRank },
    });
    edges.push({ source: id, target: markId, type: 'censoringRank', label: 'censored at rank', epistemic_status: 'observed', edge_class: 'structural' });
  } else if (centralType === 'ReportingGap') {
    const markId = `${id}#gap`;
    nodes.push({
      id: markId,
      label: `⊘ Not a value — no report filed (${attrs.gapReason ?? 'not_reported'})`,
      type: 'observation',
      degree: 0,
      attrs: { value_status: 'not_reported', gap_reason: attrs.gapReason },
    });
    edges.push({ source: id, target: markId, type: 'gapReason', label: 'gap reason', epistemic_status: 'observed', edge_class: 'structural' });
  }

  return { nodes, edges, centralId: id };
}
