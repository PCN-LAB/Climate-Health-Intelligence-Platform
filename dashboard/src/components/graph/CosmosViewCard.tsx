import { useRef, useState, type ReactNode } from 'react';
import { Button, Card, Modal, SegmentedControl } from '../ui';
import { CosmographGraph, type CosmographGraphHandle, type SpaceDimensions } from './CosmographGraph';
import { COSMOS_STYLE_DESCRIPTIONS, COSMOS_STYLE_OPTIONS, type CosmosStyle } from './cosmographPresets';
import { KeyboardElementList } from './KeyboardElementList';
import { Legend } from './Legend';
import type { Selection } from './DetailPanel';
import type { GraphEdge, GraphNode } from './types';

interface CosmosViewCardProps {
  title: string;
  description: ReactNode;
  nodes: GraphNode[];
  edges: GraphEdge[];
  /** String, not SpaceDimensions, because SegmentedControl's options are
   * string-valued; converted to the numeric 2 | 3 CosmographGraph expects
   * right before rendering it. */
  dimensions: '2' | '3';
  onDimensionsChange: (d: '2' | '3') => void;
  cosmosStyle: CosmosStyle;
  onCosmosStyleChange: (s: CosmosStyle) => void;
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

const DIMENSION_OPTIONS: { value: '2' | '3'; label: string }[] = [
  { value: '2', label: '2D' },
  { value: '3', label: '3D' },
];

/**
 * CosmographGraph's counterpart to GraphViewCard — same chrome (title,
 * legend, filter slot, canvas, keyboard-accessible element list, expand
 * modal), but around the cosmograph (GPU force layout) renderer instead of
 * Cytoscape, and a 2D/3D dimensions switch in place of the layout-algorithm
 * switch (cosmograph has one continuous force layout, not discrete
 * dagre/fcose/concentric algorithms).
 */
export function CosmosViewCard({
  title,
  description,
  nodes,
  edges,
  dimensions,
  onDimensionsChange,
  cosmosStyle,
  onCosmosStyleChange,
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
}: CosmosViewCardProps) {
  const [expanded, setExpanded] = useState(false);
  const graphRef = useRef<CosmographGraphHandle>(null);
  const graphModalRef = useRef<CosmographGraphHandle>(null);

  function focusById(id: string) {
    const edge = edges.find((e) => `${e.source}::${e.target}::${e.type}` === id);
    const kind = edge ? 'edge' : 'node';
    graphRef.current?.focusElement(id, kind);
    graphModalRef.current?.focusElement(id, kind);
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
      <CosmographGraph
        ref={modal ? graphModalRef : graphRef}
        nodes={nodes}
        edges={edges}
        dimensions={(Number(dimensions) as SpaceDimensions)}
        style={cosmosStyle}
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
          <p className="text-small text-ink-muted">{COSMOS_STYLE_DESCRIPTIONS[cosmosStyle]}</p>
        </div>
        <div className="flex flex-none flex-wrap items-center gap-2">
          <SegmentedControl
            aria-label="Style"
            options={COSMOS_STYLE_OPTIONS}
            value={cosmosStyle}
            onChange={onCosmosStyleChange}
          />
          <SegmentedControl aria-label="Dimensions" options={DIMENSION_OPTIONS} value={dimensions} onChange={onDimensionsChange} />
          <Button variant="secondary" size="sm" onClick={() => setExpanded(true)}>
            Expand
          </Button>
        </div>
      </Card.Header>
      <Card.Body className="flex min-h-0 flex-1 flex-col gap-2">
        <Legend nodes={nodes} edges={edges} />
        {filterSlot}
        {/* Same height-floor rationale as GraphViewCard: min-h-[220px], not
            min-h-0, so the keyboard element list opening below doesn't
            starve the canvas of real space. */}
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
            <div className="flex flex-none items-center gap-2">
              <SegmentedControl aria-label="Style (expanded)" options={COSMOS_STYLE_OPTIONS} value={cosmosStyle} onChange={onCosmosStyleChange} />
              <SegmentedControl aria-label="Dimensions (expanded)" options={DIMENSION_OPTIONS} value={dimensions} onChange={onDimensionsChange} />
            </div>
          </div>
          <div className="min-h-0 flex-1">{expanded && body(true)}</div>
        </div>
      </Modal>
    </Card>
  );
}
