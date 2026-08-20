// cytoscape-fcose@2.2.0 and cytoscape-dagre@2.5.0 ship no TypeScript
// declarations of their own (confirmed — no .d.ts in either package) and
// there is no @types/cytoscape-fcose / @types/cytoscape-dagre package to
// install instead. Both are used only as `cytoscape.use(plugin)` side
// effects (cytoscapeSetup.ts) — the layout options passed to
// `cy.layout({name: 'fcose' | 'dagre', ...})` are typed loosely
// (`as unknown as LayoutOptions` in CytoscapeGraph.tsx) since cytoscape's
// own LayoutOptions union doesn't know about third-party layout extensions
// either.
declare module 'cytoscape-fcose' {
  import type cytoscape from 'cytoscape';
  const ext: cytoscape.Ext;
  export default ext;
}

declare module 'cytoscape-dagre' {
  import type cytoscape from 'cytoscape';
  const ext: cytoscape.Ext;
  export default ext;
}
