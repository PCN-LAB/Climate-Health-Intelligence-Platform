import { useState } from 'react';
import { SegmentedControl } from '../ui';
import { useGraphMeta, useGraphPath } from './api';
import { Sidebar } from './Sidebar';
import { ExplorerView, DEFAULT_FOCUS } from './views/ExplorerView';
import { SchemaView } from './views/SchemaView';
import { PathwayView } from './views/PathwayView';
import { ObservationView } from './views/ObservationView';
import { CosmosView } from './views/CosmosView';
import type { Selection } from './DetailPanel';
import type { GraphEdge, GraphNode, GraphStats } from './types';

type ViewTab = 'schema' | 'pathway' | 'observation' | 'explorer' | 'cosmos';

const TAB_OPTIONS: { value: ViewTab; label: string }[] = [
  { value: 'schema', label: 'Schema' },
  { value: 'pathway', label: 'Causal pathway' },
  { value: 'observation', label: 'Observation anatomy' },
  { value: 'explorer', label: 'Explorer' },
  { value: 'cosmos', label: 'Cosmos (beta)' },
];

/**
 * CHIP Knowledge Graph screen — rebuilt on Cytoscape.js per
 * docs/KG-VIZ-SPEC.md. Four views (Schema / Causal pathway / Observation
 * anatomy / Explorer) share ONE renderer (CytoscapeGraph.tsx) and ONE
 * style contract (visualEncoding.ts); this component only owns
 * cross-view chrome: the tab switch, the shared search/stats/path/detail
 * sidebar, and the (focus, selection, path-query) state that flows into
 * whichever view is active.
 *
 * Layout target: 1360×768 (spec) — same `h-[calc(100vh-3rem)]` pattern the
 * previous build learned the hard way (`h-full` does not resolve unless
 * every ancestor has a definite height; the app shell's <main> does not).
 */
export default function GraphScreen() {
  const metaQ = useGraphMeta();

  const [activeTab, setActiveTab] = useState<ViewTab>('schema');
  const [explorerFocusId, setExplorerFocusId] = useState(DEFAULT_FOCUS);
  const [depth, setDepth] = useState(1);
  const [selection, setSelection] = useState<Selection>(undefined);
  const [nodesInView, setNodesInView] = useState<GraphNode[]>([]);
  const [pathQuery, setPathQuery] = useState<{ from?: string; to?: string }>({});

  const pathQ = useGraphPath(pathQuery.from, pathQuery.to);

  function handleTabChange(tab: ViewTab) {
    setActiveTab(tab);
    setSelection(undefined);
  }

  function handleFocusEntity(id: string) {
    setExplorerFocusId(id);
    setActiveTab('explorer');
    setSelection({ kind: 'node', id });
  }

  function handleReset() {
    setSelection(undefined);
    setPathQuery({});
  }

  function handleSelectNode(id: string) {
    setSelection({ kind: 'node', id });
  }
  function handleSelectEdge(id: string, edge: GraphEdge) {
    setSelection({ kind: 'edge', id, edge });
  }
  function handleClearSelection() {
    setSelection(undefined);
  }

  const [explorerStats, setExplorerStats] = useState<GraphStats | undefined>(undefined);

  return (
    <div data-chip-root className="flex h-[calc(100vh-3rem)] min-h-0 flex-col gap-3 p-4">
      <header className="flex flex-none flex-wrap items-baseline justify-between gap-4">
        <div>
          <p className="text-body text-ink-muted">
            {metaQ.data
              ? `${metaQ.data.total_entities.toLocaleString()} entities · ${metaQ.data.total_relations.toLocaleString()} relations in the store · ${metaQ.data.store.triples.toLocaleString()} RDF triples`
              : metaQ.isLoading
                ? 'Connecting to the graph store — first request after a restart can take a few seconds…'
                : 'Graph metadata unavailable.'}
          </p>
        </div>
        <SegmentedControl aria-label="Knowledge graph view" options={TAB_OPTIONS} value={activeTab} onChange={handleTabChange} />
      </header>

      <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_320px] gap-3 overflow-y-auto">
        <div className="col-start-1 row-start-1 flex min-h-0 flex-col">
          {activeTab === 'schema' && (
            <SchemaView
              selection={selection}
              onSelectNode={handleSelectNode}
              onSelectEdge={handleSelectEdge}
              onClearSelection={handleClearSelection}
              onNodesInViewChange={setNodesInView}
            />
          )}
          {activeTab === 'pathway' && (
            <PathwayView
              selection={selection}
              onSelectNode={handleSelectNode}
              onSelectEdge={handleSelectEdge}
              onClearSelection={handleClearSelection}
              onNodesInViewChange={setNodesInView}
            />
          )}
          {activeTab === 'observation' && (
            <ObservationView
              selection={selection}
              onSelectNode={handleSelectNode}
              onSelectEdge={handleSelectEdge}
              onClearSelection={handleClearSelection}
              onNodesInViewChange={setNodesInView}
            />
          )}
          {activeTab === 'explorer' && (
            <ExplorerView
              focusId={explorerFocusId}
              depth={depth}
              onDepthChange={setDepth}
              selection={selection}
              onSelectNode={handleSelectNode}
              onSelectEdge={handleSelectEdge}
              onClearSelection={handleClearSelection}
              pathResult={pathQ.data}
              onStatsChange={setExplorerStats}
              onNodesInViewChange={setNodesInView}
            />
          )}
          {activeTab === 'cosmos' && (
            <CosmosView
              selection={selection}
              onSelectNode={handleSelectNode}
              onSelectEdge={handleSelectEdge}
              onClearSelection={handleClearSelection}
              pathResult={pathQ.data}
              onStatsChange={setExplorerStats}
              onNodesInViewChange={setNodesInView}
            />
          )}
        </div>

        <div className="col-start-2 row-start-1 flex min-h-0 flex-col">
          <Sidebar
            stats={activeTab === 'explorer' || activeTab === 'cosmos' ? explorerStats : undefined}
            statsLoading={(activeTab === 'explorer' || activeTab === 'cosmos') && explorerStats === undefined}
            onFocusEntity={handleFocusEntity}
            selection={selection}
            nodesInView={nodesInView}
            onClearSelection={handleClearSelection}
            onReset={handleReset}
            pathQuery={pathQuery}
            onPathQueryChange={setPathQuery}
            pathResult={pathQ.data}
            pathLoading={pathQ.isLoading}
          />
        </div>
      </div>
    </div>
  );
}
