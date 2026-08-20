// Single registration point for Cytoscape + its layout extensions.
// ES modules are singleton-cached, so importing THIS module (never
// `cytoscape` directly) anywhere in this directory guarantees
// `cytoscape.use(...)` runs exactly once, at module-evaluation time,
// before any component constructs a `cytoscape({...})` instance.
// cytoscape@3.34.1 / cytoscape-fcose@2.2.0 / cytoscape-dagre@2.5.0 — do not
// change these versions, they are the ones verified to load on Node 18.
import cytoscape from 'cytoscape';
import fcose from 'cytoscape-fcose';
import dagre from 'cytoscape-dagre';

cytoscape.use(fcose);
cytoscape.use(dagre);

export default cytoscape;
export type {
  Core,
  ElementDefinition,
  NodeSingular,
  EdgeSingular,
  LayoutOptions,
  StylesheetJson,
  StylesheetJsonBlock,
  EventObject,
} from 'cytoscape';
