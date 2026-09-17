import { Pill, Skeleton } from '../ui';
import { useGraphNode } from './api';
import {
  EPISTEMIC_LABEL,
  getCorrelationStats,
  getEdgeClassVisual,
  getNodeVisual,
  normalizeEdgeClass,
  normalizeNodeClass,
  SIGNIFICANCE_LABEL,
} from './visualEncoding';
import { ShapeIcon } from './ShapeIcon';
import type { GraphEdge, GraphNode } from './types';

export type Selection = { kind: 'node'; id: string } | { kind: 'edge'; id: string; edge: GraphEdge } | undefined;

interface DetailPanelProps {
  selection: Selection;
  nodesInView: GraphNode[];
  onClose: () => void;
}

/**
 * "Click a node OR an edge -> detail panel with full attributes, IRI,
 * provenance, ontology mappings. Edges must be selectable, not just
 * nodes." (task requirement 4) — this is the one panel that handles both,
 * so a user finding a wrong mapping "by eye" always has one place to
 * confirm it.
 */
export function DetailPanel({ selection, nodesInView, onClose }: DetailPanelProps) {
  if (!selection) {
    return (
      <section aria-label="Element detail" className="rounded border border-dashed border-border/25 p-3 text-small text-muted">
        Select a node or an edge — by clicking it, tabbing to it, or picking it from "Browse all
        elements" below the canvas — to see its full attributes, IRI, provenance, and ontology
        mappings.
      </section>
    );
  }
  if (selection.kind === 'edge') {
    return <EdgeDetail edge={selection.edge} nodesInView={nodesInView} onClose={onClose} />;
  }
  return <NodeDetail nodeId={selection.id} onClose={onClose} />;
}

function EdgeDetail({ edge, nodesInView, onClose }: { edge: GraphEdge; nodesInView: GraphNode[]; onClose: () => void }) {
  const edgeClass = normalizeEdgeClass(edge);
  const classVisual = getEdgeClassVisual(edgeClass);
  const sourceLabel = nodesInView.find((n) => n.id === edge.source)?.label ?? edge.source;
  const targetLabel = nodesInView.find((n) => n.id === edge.target)?.label ?? edge.target;
  const stats = getCorrelationStats(edge);

  return (
    <section aria-label="Edge detail" className="flex flex-col gap-2 rounded border border-border/10 bg-surface p-3 shadow-sm">
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-h3 text-ink">{edge.type}</h3>
        <button type="button" onClick={onClose} aria-label="Clear selection" className="text-ink-muted hover:text-ink">
          ×
        </button>
      </div>
      <p className="text-small text-ink-2">
        <span className="font-semibold">{sourceLabel}</span> <span aria-hidden="true">→</span>{' '}
        <span className="font-semibold">{targetLabel}</span>
      </p>
      <div className="flex flex-wrap items-center gap-1.5">
        <Pill tone="info">{classVisual.label}</Pill>
        <Pill tone={edge.epistemic_status === 'observed' ? 'low' : edge.epistemic_status === 'asserted' ? 'info' : 'med'}>
          {edge.epistemic_status}
        </Pill>
        {edge.weight != null && <Pill tone="neutral">weight {edge.weight}</Pill>}
        {stats && (
          <Pill tone={stats.significant ? 'info' : 'neutral'} title={SIGNIFICANCE_LABEL[String(stats.significant) as 'true' | 'false']}>
            {stats.significant ? 'Significant (p<0.05)' : 'Not significant'}
          </Pill>
        )}
      </div>
      <p className="text-small text-muted" title={EPISTEMIC_LABEL[edge.epistemic_status]}>
        {EPISTEMIC_LABEL[edge.epistemic_status]}
      </p>
      {stats && (
        <p className="rounded border border-border/10 bg-surface-sunk px-2 py-1.5 text-small text-ink-2">
          {SIGNIFICANCE_LABEL[String(stats.significant) as 'true' | 'false']}.{' '}
          Standardized β = {stats.beta1.toFixed(3)}, 95% CI [{stats.ci95[0].toFixed(3)}, {stats.ci95[1].toFixed(3)}],
          bootstrap p {stats.pDisplay} ({stats.nExact.toLocaleString()} exact + {stats.nCensored.toLocaleString()}{' '}
          rank-censored district-weeks, {stats.nDistricts} districts).
        </p>
      )}
      {edge.evidence && (
        <div>
          <p className="text-small font-bold uppercase tracking-[0.06em] text-muted">Evidence</p>
          <p className="mt-0.5 text-small text-ink-2">{edge.evidence}</p>
        </div>
      )}
      <p className="text-small text-muted">
        Label: <span className="text-ink-2">{edge.label}</span>
      </p>
      {edge.attrs && Object.keys(edge.attrs).length > 0 && <DetailKeyValue title="Attributes" obj={edge.attrs} />}
      <DetailKeyValue title="Endpoints (raw ids)" obj={{ source: edge.source, target: edge.target }} />
    </section>
  );
}

function NodeDetail({ nodeId, onClose }: { nodeId: string; onClose: () => void }) {
  const detailQ = useGraphNode(nodeId);
  const d = detailQ.data;
  const nodeClass = d ? normalizeNodeClass({ id: d.id ?? nodeId, type: d.type ?? '', attrs: d.attrs ?? {} }) : undefined;
  const visual = nodeClass ? getNodeVisual(nodeClass) : undefined;

  return (
    <section aria-label="Node detail" className="flex flex-col gap-2 rounded border border-border/10 bg-surface p-3 shadow-sm">
      <div className="flex items-start justify-between gap-2">
        <h3 className="flex items-center gap-2 text-h3 text-ink">
          {visual && <ShapeIcon shape={visual.shape} color="currentColor" size={16} />}
          {d?.label ?? nodeId}
        </h3>
        <button type="button" onClick={onClose} aria-label="Clear selection" className="text-ink-muted hover:text-ink">
          ×
        </button>
      </div>
      {detailQ.isLoading && <Skeleton className="h-24 w-full" />}
      {detailQ.isError && <p className="text-risk-high">Could not load /api/graph/node/{nodeId}.</p>}
      {d && (
        <>
          {visual && (
            <p className="text-small text-ink-muted">
              {visual.label}
              {d.degree !== undefined ? ` · degree ${d.degree}` : ''}
            </p>
          )}

          {visual?.isNotAValue && (
            <p className="rounded border border-risk-med/40 bg-risk-med-wash px-2 py-1 text-small font-semibold text-risk-med">
              This is NOT a measured value — {visual.nodeClass === 'ReportingGap' ? 'no report was filed for this cell' : 'the true count is unknown, only an upper bound from rank-censoring'}.
            </p>
          )}

          {d.value_status && (
            <p className="text-small">
              <span className="font-bold">Value status:</span> {d.value_status}
              {d.value_status === 'rank_censored' && d.upper_bound != null && <> — true value ≤ {d.upper_bound}</>}
            </p>
          )}

          {d.attrs && Object.keys(d.attrs).length > 0 && <DetailKeyValue title="Attributes" obj={d.attrs} />}

          {d.doid_envo_mappings && d.doid_envo_mappings.length > 0 && (
            <div>
              <p className="text-small font-bold uppercase tracking-[0.06em] text-muted">DOID / ENVO mapping</p>
              <ul className="mt-1 flex flex-col gap-0.5">
                {d.doid_envo_mappings.map((m) => (
                  <li key={m.id} className="text-small text-ink-2">
                    {m.predicate} → {m.label} ({m.id})
                  </li>
                ))}
              </ul>
            </div>
          )}

          {d.neighbours_by_relation && d.neighbours_by_relation.length > 0 && (
            <div>
              <p className="text-small font-bold uppercase tracking-[0.06em] text-muted">Neighbours by relation</p>
              <ul className="mt-1 flex flex-col gap-0.5">
                {d.neighbours_by_relation.map((r) => (
                  <li key={r.relation} className="flex justify-between text-small text-ink-2">
                    <span>{r.relation}</span>
                    <span className="text-muted">{r.count}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {d.provenance && Object.keys(d.provenance).length > 0 && <DetailKeyValue title="Provenance" obj={d.provenance} />}

          <RawPassthrough detail={d} />
        </>
      )}
    </section>
  );
}

const KNOWN_KEYS = new Set([
  'id',
  'label',
  'type',
  'degree',
  'attrs',
  'doid_envo_mappings',
  'neighbours_by_relation',
  'provenance',
  'value_status',
  'upper_bound',
  'censoring_rank',
]);

function RawPassthrough({ detail }: { detail: Record<string, unknown> }) {
  const extra = Object.entries(detail).filter(([k]) => !KNOWN_KEYS.has(k));
  if (extra.length === 0) return null;
  return <DetailKeyValue title="Other properties (raw store lookup)" obj={Object.fromEntries(extra)} />;
}

function DetailKeyValue({ title, obj }: { title: string; obj: Record<string, unknown> }) {
  return (
    <div>
      <p className="text-small font-bold uppercase tracking-[0.06em] text-muted">{title}</p>
      <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-2 gap-y-0.5">
        {Object.entries(obj).map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-small text-muted">{k}</dt>
            <dd className="truncate text-small text-ink-2" title={String(v)}>
              {typeof v === 'object' ? JSON.stringify(v) : String(v)}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
