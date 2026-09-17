import { useMemo } from 'react';
import { ShapeIcon } from './ShapeIcon';
import {
  ALL_EPISTEMIC_STATUSES,
  EPISTEMIC_LABEL,
  EPISTEMIC_LINE_STYLE,
  getCorrelationStats,
  getEdgeClassVisual,
  getNodeVisual,
  normalizeEdgeClass,
  normalizeNodeClass,
  resolveColors,
  SIGNIFICANCE_LABEL,
  type NodeClass,
} from './visualEncoding';
import type { EdgeClass, GraphEdge, GraphNode } from './types';

interface LegendProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  className?: string;
}

/**
 * Legend covering every node class and edge class ACTUALLY PRESENT in the
 * current view (task requirement 4) — not a static key of everything the
 * app knows about, which would mislead about what's on screen right now.
 */
export function Legend({ nodes, edges, className }: LegendProps) {
  const colors = useMemo(() => resolveColors(), [nodes, edges]);

  const presentNodeClasses = useMemo(() => {
    const s = new Set<NodeClass>();
    for (const n of nodes) s.add(normalizeNodeClass(n));
    return Array.from(s);
  }, [nodes]);

  const presentEdgeClasses = useMemo(() => {
    const s = new Set<EdgeClass>();
    for (const e of edges) s.add(normalizeEdgeClass(e));
    return Array.from(s);
  }, [edges]);

  const presentEpistemic = useMemo(() => {
    const s = new Set(edges.map((e) => e.epistemic_status));
    return ALL_EPISTEMIC_STATUSES.filter((s2) => s.has(s2));
  }, [edges]);

  // Only shown when at least one CORRELATES_WITH edge actually carries a
  // computed significance (pipeline/analysis/compute_pathway_edge_weights.py)
  // — an "opacity" legend row would be noise on views with nothing to test.
  const presentSignificance = useMemo(() => {
    const s = new Set<'true' | 'false'>();
    for (const e of edges) {
      const stats = getCorrelationStats(e);
      if (stats) s.add(stats.significant ? 'true' : 'false');
    }
    return Array.from(s).sort(); // 'false' before 'true'
  }, [edges]);

  if (nodes.length === 0 && edges.length === 0) return null;

  return (
    <div className={`flex flex-col gap-2 text-small text-ink-muted ${className ?? ''}`}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        {presentNodeClasses.map((cls) => {
          const v = getNodeVisual(cls);
          return (
            <span key={cls} className="flex items-center gap-1.5" title={v.label}>
              <ShapeIcon shape={v.shape} color={colors.node[cls]} size={14} dashed={v.isNotAValue} />
              {v.label}
            </span>
          );
        })}
      </div>
      {(presentEdgeClasses.length > 0 || presentEpistemic.length > 0) && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-border/10 pt-1.5">
          {presentEdgeClasses.map((cls) => {
            const v = getEdgeClassVisual(cls);
            return (
              <span key={cls} className="flex items-center gap-1.5" title={v.label}>
                <svg width="18" height="8" aria-hidden="true">
                  <line x1="0" y1="4" x2="18" y2="4" stroke={colors.edge[cls]} strokeWidth={2.5} />
                </svg>
                {v.label}
              </span>
            );
          })}
          {presentEpistemic.map((status) => (
            <span key={status} className="flex items-center gap-1.5" title={EPISTEMIC_LABEL[status]}>
              <svg width="18" height="8" aria-hidden="true">
                <line
                  x1="0"
                  y1="4"
                  x2="18"
                  y2="4"
                  stroke={colors.inkMuted}
                  strokeWidth={2.5}
                  strokeDasharray={
                    EPISTEMIC_LINE_STYLE[status] === 'dashed' ? '5,3' : EPISTEMIC_LINE_STYLE[status] === 'dotted' ? '1.5,2.5' : undefined
                  }
                />
              </svg>
              {status}
            </span>
          ))}
          {presentSignificance.map((sig) => (
            <span key={sig} className="flex items-center gap-1.5" title={SIGNIFICANCE_LABEL[sig]}>
              <svg width="18" height="8" aria-hidden="true">
                <line x1="0" y1="4" x2="18" y2="4" stroke={colors.edge.causal} strokeWidth={2.5} opacity={sig === 'true' ? 0.95 : 0.35} />
              </svg>
              {sig === 'true' ? 'significant (tested)' : 'not significant (tested)'}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
