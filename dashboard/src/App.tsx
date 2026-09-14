import { lazy, Suspense } from 'react';
import { Route, Routes } from 'react-router-dom';
import AppShell from './components/layout/AppShell';
import OverviewScreen from './components/overview/OverviewScreen';
import NotBuilt from './components/layout/NotBuilt';

// Route-level code splitting: MapLibre GL + @carbon/charts are heavy and
// should not block the Overview screen's first paint (per subsystem-06
// §3.4's low-bandwidth budget — the landing route stays light, the map and
// chart-heavy chunks load on demand).
const MapScreen = lazy(() => import('./components/map/MapScreen'));
const DistrictDetailScreen = lazy(() => import('./components/district/DistrictDetailScreen'));
const StyleGuideScreen = lazy(() => import('./components/styleguide/StyleGuideScreen'));
const NlpInspectorScreen = lazy(() => import('./components/nlp/NlpInspectorScreen'));
const TrendsScreen = lazy(() => import('./components/trends/TrendsScreen'));
const PipelineMonitorScreen = lazy(() => import('./components/pipeline/PipelineMonitorScreen'));
const ForecastScreen = lazy(() => import('./components/forecast/ForecastScreen'));

// The Knowledge Graph screen is being built concurrently by a sibling
// worker at src/components/graph/GraphScreen.tsx (see docs/
// UI-REDESIGN-SPEC.md §1.5-1.6). We own /graph's ROUTE, not its
// component — import.meta.glob resolves at build time against whatever
// files actually exist on disk, so this compiles cleanly whether or not
// that file has landed yet: found -> lazy-load it for real; not found ->
// fall back to the same honest "Not built yet" placeholder as the other
// unbuilt routes, never a broken import.
const graphModules = import.meta.glob('./components/graph/GraphScreen.tsx');
const GRAPH_MODULE_PATH = './components/graph/GraphScreen.tsx';
const GraphScreen = graphModules[GRAPH_MODULE_PATH]
  ? lazy(graphModules[GRAPH_MODULE_PATH] as () => Promise<{ default: React.ComponentType }>)
  : null;

// Standalone reagraph (WebGL) evaluation route — not part of the KG-VIZ-SPEC
// tab set, just a side-by-side comparison of a candidate renderer against
// the shipped CytoscapeGraph, fed from the same /api/graph data. Remove this
// route once the comparison is done, one way or the other.
const ReagraphExplorer = lazy(() => import('./components/graph/ReagraphExplorer'));

function RouteFallback() {
  return <div className="p-gutter text-body text-ink-muted">Loading…</div>;
}

export default function App() {
  return (
    <AppShell>
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route path="/" element={<OverviewScreen />} />
          <Route path="/map" element={<MapScreen />} />
          <Route path="/district/:pcode" element={<DistrictDetailScreen />} />
          <Route path="/styleguide" element={<StyleGuideScreen />} />
          <Route
            path="/graph"
            element={
              GraphScreen ? (
                <GraphScreen />
              ) : (
                <NotBuilt
                  title="Knowledge Graph"
                  description="The Knowledge Graph screen is being built separately (causal-pathway diagram, entity search, DOID/ENVO mappings). Not wired into this route yet."
                />
              )
            }
          />
          <Route path="/graph-reagraph" element={<ReagraphExplorer />} />
          <Route path="/trends" element={<TrendsScreen />} />
          <Route path="/forecast" element={<ForecastScreen />} />
          <Route path="/nlp" element={<NlpInspectorScreen />} />
          <Route path="/pipeline" element={<PipelineMonitorScreen />} />
        </Routes>
      </Suspense>
    </AppShell>
  );
}
