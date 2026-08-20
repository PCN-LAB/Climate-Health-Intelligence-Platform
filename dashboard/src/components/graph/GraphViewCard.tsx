import { useRef, useState, type ReactNode } from 'react';
import { Button, Card, Modal, SegmentedControl } from '../ui';
import { CytoscapeGraph, type CytoscapeGraphHandle, type LayoutName } from './CytoscapeGraph';
import { KeyboardElementList } from './KeyboardElementList';
import { Legend } from './Legend';
import type { Selection } from './DetailPanel';
import type { GraphEdge, GraphNode } from './types';

interface GraphViewCardProps {
  title: string;
  description: ReactNode;
  nodes: GraphNode[];
  edges: GraphEdge[];
  layout: LayoutName;
  onLayoutChange: (l: LayoutName) => void;
  edgeLabelMode: 'always' | 'hover';
  concentricFocusId?: string;
  selection: Selection;
  onSelectNode: (id: string) => void;
  onSelectEdge: (id: string, edge: GraphEdge) => void;
  onBackgroundClick: () => void;
  highlightNodeIds?: Set<string>;
  highlightEdgeIds?: Set<string>;
  ariaLabel: string;
  isLoading?: boolean;
  loadingLabel?: string;
  errorNode?: ReactNode;
  filterSlot?: ReactNode;
}

const LAYOUT_OPTIONS: { value: LayoutName; label: string }[] = [
  { value: 'dagre', label: 'Layered (dagre)' },
  { value: 'fcose', label: 'Force (fcose)' },
  { value: 'concentric', label: 'Ego (concentric)' },
];

/**
 * Shared shell around the ONE Cytoscape renderer (task requirement 1):
 * header (title + layout switch + legend + expand), the canvas itself,
 * an optional filter slot, and the keyboard-accessible element list. Every
 * one of the four views (Schema/Pathway/Observation/Explorer) renders
 * exactly this component with different data — no view reimplements any
 * of this chrome.
 */
export function GraphViewCard({
  title,
  description,
  nodes,
  edges,
  layout,
  onLayoutChange,
  edgeLabelMode,
  concentricFocusId,
  selection,
  onSelectNode,
  onSelectEdge,
  onBackgroundClick,
  highlightNodeIds,
  highlightEdgeIds,
  ariaLabel,
  isLoading,
  loadingLabel,
  errorNode,
  filterSlot,
}: GraphViewCardProps) {
  const [expanded, setExpanded] = useState(false);
  const cyRef = useRef<CytoscapeGraphHandle>(null);
  const cyModalRef = useRef<CytoscapeGraphHandle>(null);

  function focusById(id: string) {
    const edge = edges.find((e) => `${e.source}::${e.target}::${e.type}` === id);
    if (edge) {
      cyRef.current?.focusElement(id, 'edge');
      cyModalRef.current?.focusElement(id, 'edge');
    } else {
      cyRef.current?.focusElement(id, 'node');
      cyModalRef.current?.focusElement(id, 'node');
    }
  }

  const body = (modal: boolean) => {
    if (isLoading) {
      return <p className="grid h-full place-items-center text-body text-ink-muted">{loadingLabel ?? 'Loading…'}</p>;
    }
    if (errorNode) {
      return <div className="grid h-full place-items-center p-4">{errorNode}</div>;
    }
    if (nodes.length === 0) {
      return <p className="grid h-full place-items-center text-body text-ink-muted">No elements to draw for this view yet.</p>;
    }
    return (
      <CytoscapeGraph
        ref={modal ? cyModalRef : cyRef}
        nodes={nodes}
        edges={edges}
        layout={layout}
        concentricFocusId={concentricFocusId}
        edgeLabelMode={edgeLabelMode}
        selectedId={selection?.id}
        selectedKind={selection?.kind}
        onSelectNode={onSelectNode}
        onSelectEdge={onSelectEdge}
        onBackgroundClick={onBackgroundClick}
        highlightNodeIds={highlightNodeIds}
        highlightEdgeIds={highlightEdgeIds}
        ariaLabel={modal ? `${ariaLabel}, expanded view` : ariaLabel}
      />
    );
  };

  return (
    <Card density="comfortable" className="flex min-h-0 flex-1 flex-col">
      <Card.Header className="flex-wrap gap-2">
        <div className="min-w-0">
          <h2 className="text-h2 text-ink">{title}</h2>
          <p className="text-body text-ink-muted">{description}</p>
        </div>
        <div className="flex flex-none flex-wrap items-center gap-2">
          <SegmentedControl aria-label="Layout" options={LAYOUT_OPTIONS} value={layout} onChange={onLayoutChange} />
          <Button variant="secondary" size="sm" onClick={() => setExpanded(true)}>
            Expand
          </Button>
        </div>
      </Card.Header>
      <Card.Body className="flex min-h-0 flex-1 flex-col gap-2">
        <Legend nodes={nodes} edges={edges} />
        {filterSlot}
        {/* min-h-[220px], not min-h-0: the canvas sits above the
            "Browse all elements" keyboard list in this same flex column —
            with min-h-0 it could get crushed toward zero when that list is
            opened and has many rows, which starves Cytoscape's fit() of
            real space and left the graph rendered as a speck (found live
            2026-08-20). A height floor keeps the canvas usable; the
            keyboard list scrolls internally (max-h-48) instead. */}
        <div className="min-h-[220px] flex-1">{expanded ? null : body(false)}</div>
        <KeyboardElementList
          nodes={nodes}
          edges={edges}
          selectedId={selection?.id}
          onFocusNode={(id) => {
            onSelectNode(id);
            focusById(id);
          }}
          onFocusEdge={(id, edge) => {
            onSelectEdge(id, edge);
            focusById(id);
          }}
        />
      </Card.Body>

      <Modal
        open={expanded}
        onClose={() => setExpanded(false)}
        title={`${title} — expanded`}
        className="!w-[min(1320px,calc(100vw-2rem))] !max-h-[min(760px,calc(100dvh-2rem))]"
      >
        <div className="flex h-[600px] flex-col gap-2">
          <div className="flex items-center justify-between gap-3">
            <Legend nodes={nodes} edges={edges} />
            <SegmentedControl aria-label="Layout (expanded)" options={LAYOUT_OPTIONS} value={layout} onChange={onLayoutChange} />
          </div>
          <div className="min-h-0 flex-1">{expanded && body(true)}</div>
        </div>
      </Modal>
    </Card>
  );
}
