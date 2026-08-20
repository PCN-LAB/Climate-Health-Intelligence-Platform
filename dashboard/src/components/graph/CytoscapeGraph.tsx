import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react';
import cytoscape, { type Core, type EventObject, type LayoutOptions, type NodeSingular } from './cytoscapeSetup';
import { buildElements, edgeId, type BuildElementsOptions } from './elements';
import { buildStylesheet } from './stylesheet';
import type { GraphEdge, GraphNode } from './types';

export type LayoutName = 'dagre' | 'fcose' | 'concentric';

export interface CytoscapeGraphHandle {
  /** Selects + centers a node or edge by id — the hook the keyboard
   * element list (KeyboardElementList.tsx) drives so every element is
   * reachable and inspectable without a mouse (task requirement 4). */
  focusElement: (id: string, kind: 'node' | 'edge') => void;
  fit: () => void;
}

interface CytoscapeGraphProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  layout: LayoutName;
  /** Root for the concentric (ego) layout — ignored by dagre/fcose. */
  concentricFocusId?: string;
  /** Sparse views (schema/pathway/observation) show edge labels always;
   * dense ones (explorer) only on hover/selection. */
  edgeLabelMode: 'always' | 'hover';
  selectedId: string | undefined;
  selectedKind: 'node' | 'edge' | undefined;
  onSelectNode: (id: string) => void;
  onSelectEdge: (id: string, edge: GraphEdge) => void;
  onBackgroundClick: () => void;
  highlightNodeIds?: Set<string>;
  highlightEdgeIds?: Set<string>;
  ariaLabel: string;
}

/**
 * THE single Cytoscape renderer (task requirement 1) — every one of the
 * four views (Schema/Pathway/Observation/Explorer) mounts this component
 * with different `nodes`/`edges`/`layout` props; it never special-cases
 * which view it's in. Styling comes entirely from stylesheet.ts, which
 * reads data(nodeClass)/data(edgeClass)/data(epistemicStatus) — set once
 * per element in elements.ts — so there is exactly one visual language.
 */
export const CytoscapeGraph = forwardRef<CytoscapeGraphHandle, CytoscapeGraphProps>(function CytoscapeGraph(
  {
    nodes,
    edges,
    layout,
    concentricFocusId,
    edgeLabelMode,
    selectedId,
    selectedKind,
    onSelectNode,
    onSelectEdge,
    onBackgroundClick,
    highlightNodeIds,
    highlightEdgeIds,
    ariaLabel,
  },
  ref,
) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  // Latest callbacks in refs so the one-time event-binding effect never
  // needs to re-bind (avoids tearing down/rebuilding cy on every parent
  // re-render, which is what would make layouts "reshuffle").
  const callbacks = useRef({ onSelectNode, onSelectEdge, onBackgroundClick });
  callbacks.current = { onSelectNode, onSelectEdge, onBackgroundClick };
  const edgesRef = useRef(edges);
  edgesRef.current = edges;
  // Dedup guard for the data-effect further down — declared here (not
  // inline where it's read) so the mount effect can also reset it when cy
  // is (re)created. See the comment in that effect's cleanup.
  const lastSignature = useRef<string>('');
  // True once the user has manually panned/zoomed (gesture-originated —
  // see the `evt.originalEvent` check below) — after that, container
  // resizes (e.g. the keyboard element list expanding/collapsing below
  // the canvas, which shrinks the canvas's flex-1 share) stop
  // auto-re-fitting, so we never fight a deliberate manual zoom.
  const userInteracted = useRef(false);

  // ---- mount: construct cy once -------------------------------------
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const cy = cytoscape({
      container,
      elements: [],
      style: buildStylesheet(document.documentElement, { cornerRadius: 4, edgeLabelMode }),
      wheelSensitivity: 0.25,
      minZoom: 0.15,
      maxZoom: 3,
      boxSelectionEnabled: false,
      autounselectify: false,
    });
    cyRef.current = cy;

    cy.on('tap', 'node', (evt: EventObject) => callbacks.current.onSelectNode(evt.target.id()));
    cy.on('tap', 'edge', (evt: EventObject) => {
      const id = evt.target.id();
      const raw = edgesRef.current.find((e) => edgeId(e) === id);
      if (raw) callbacks.current.onSelectEdge(id, raw);
    });
    cy.on('tap', (evt: EventObject) => {
      if (evt.target === cy) callbacks.current.onBackgroundClick();
    });
    cy.on('mouseover', 'edge', (evt: EventObject) => evt.target.addClass('chip-show-label'));
    cy.on('mouseout', 'edge', (evt: EventObject) => {
      if (!evt.target.selected()) evt.target.removeClass('chip-show-label');
    });

    cy.on('pan zoom', (evt: EventObject) => {
      if (evt.originalEvent) userInteracted.current = true;
    });

    // Re-fit on container resize — not just at mount — so a layout change
    // elsewhere on the page (e.g. the keyboard element list below the
    // canvas expanding, which shrinks the canvas's flex-1 share) doesn't
    // strand the graph rendered at a stale size (found live 2026-08-20:
    // expanding "Browse all elements" shrank the canvas but the
    // already-computed fit didn't update, so the graph rendered as a
    // speck in the corner of the new, smaller box). Skipped once the user
    // has manually panned/zoomed so this never fights a deliberate zoom.
    // Debounced: a <details> expand/collapse fires several ResizeObserver
    // notifications in quick succession as the browser reflows (also
    // reproduced live 2026-08-20 — fitting against an intermediate,
    // not-yet-settled size left zoom stuck far too small); only the size
    // ~150ms after the last notification is trustworthy.
    let resizeTimer: ReturnType<typeof setTimeout> | undefined;
    const ro = new ResizeObserver(() => {
      cy.resize();
      if (resizeTimer) clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {
        cy.resize();
        if (!userInteracted.current && cy.elements().length > 0) cy.fit(cy.elements(), 40);
      }, 150);
    });
    ro.observe(container);

    // Theme change (carbon <-> fluent) changes --radius-* (and would
    // change any --color-* that ever diverges between themes) — rebuild
    // the whole stylesheet from freshly-read computed styles rather than
    // caching colours once at mount.
    const mo = new MutationObserver(() => {
      const radius = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--radius').trim()) || 4;
      cy.style(buildStylesheet(document.documentElement, { cornerRadius: radius, edgeLabelMode }));
    });
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

    // Force the data-effect below to repopulate this fresh cy instance even
    // if the node/edge signature hasn't changed since last mount — without
    // this, React 18 StrictMode's dev-only double-invoke (setup -> cleanup
    // -> setup) destroys cy1 then creates cy2, but the signature-dedup ref
    // below still remembers "already added" from cy1's run and never
    // re-adds anything to cy2, leaving an empty-looking canvas with a
    // correctly-sized container (found live 2026-08-20 via a
    // window.__cyDebug probe: cy.nodes().length was 0 despite the
    // keyboard element list correctly showing 123 nodes).
    lastSignature.current = '';

    return () => {
      if (resizeTimer) clearTimeout(resizeTimer);
      ro.disconnect();
      mo.disconnect();
      cy.destroy();
      cyRef.current = null;
    };
    // edgeLabelMode intentionally NOT in deps: changing it rebuilds the
    // stylesheet via the dedicated effect below instead of tearing down cy.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---- edgeLabelMode change: restyle only, no element rebuild --------
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    const radius = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--radius').trim()) || 4;
    cy.style(buildStylesheet(document.documentElement, { cornerRadius: radius, edgeLabelMode }));
  }, [edgeLabelMode]);

  // ---- data change: rebuild elements + run layout ---------------------
  // Keyed on a signature of the actual node/edge id sets (+ layout name),
  // NOT on array identity, so an unrelated parent re-render (e.g. a
  // filter checkbox that happens not to change the visible set) never
  // reshuffles the layout — spec §3's determinism requirement.
  const signature = [layout, nodes.map((n) => n.id).sort().join(','), edges.map((e) => edgeId(e)).sort().join(',')].join('|');
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    if (lastSignature.current === signature) return;
    lastSignature.current = signature;
    userInteracted.current = false; // fresh data -> re-arm auto-fit-on-resize

    const rect = containerRef.current?.getBoundingClientRect();
    const opts: BuildElementsOptions = { seedWidth: rect?.width || 900, seedHeight: rect?.height || 600 };
    cy.elements().remove();
    cy.add(buildElements(nodes, edges, opts));

    const layoutOptions = makeLayoutOptions(layout, concentricFocusId, cy);
    const l = cy.layout(layoutOptions);
    l.one('layoutstop', () => {
      if (cy.elements().length > 0) cy.fit(cy.elements(), 40);
    });
    l.run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);

  // ---- selection sync --------------------------------------------------
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements(':selected').unselect();
    if (selectedId) {
      const ele = cy.getElementById(selectedId);
      if (ele.nonempty()) {
        ele.select();
        if (selectedKind === 'edge') ele.addClass('chip-show-label');
      }
    }
  }, [selectedId, selectedKind]);

  // ---- path-trace highlight -------------------------------------------
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().removeClass('chip-dim chip-highlight');
    if (highlightNodeIds && highlightNodeIds.size > 0) {
      cy.nodes().forEach((n) => {
        if (highlightNodeIds.has(n.id())) n.addClass('chip-highlight');
        else n.addClass('chip-dim');
      });
      cy.edges().forEach((e) => {
        if (highlightEdgeIds?.has(e.id())) e.addClass('chip-highlight');
        else e.addClass('chip-dim');
      });
    }
  }, [highlightNodeIds, highlightEdgeIds]);

  useImperativeHandle(ref, () => ({
    focusElement(id, kind) {
      const cy = cyRef.current;
      if (!cy) return;
      const ele = cy.getElementById(id);
      if (ele.empty()) return;
      cy.elements(':selected').unselect();
      ele.select();
      if (kind === 'node') {
        cy.animate({ center: { eles: ele }, duration: 150 });
      } else {
        cy.animate({ center: { eles: ele }, duration: 150 });
      }
      if (kind === 'node') callbacks.current.onSelectNode(id);
      else {
        const raw = edgesRef.current.find((e) => edgeId(e) === id);
        if (raw) callbacks.current.onSelectEdge(id, raw);
      }
    },
    fit() {
      const cy = cyRef.current;
      if (cy && cy.elements().length > 0) cy.fit(cy.elements(), 40);
    },
  }));

  return (
    <div
      ref={containerRef}
      role="application"
      aria-label={ariaLabel}
      className="h-full w-full rounded bg-surface-sunk"
    />
  );
});

function makeLayoutOptions(name: LayoutName, concentricFocusId: string | undefined, cy: Core) {
  if (name === 'dagre') {
    // Top-to-bottom, not left-to-right: this app's canvas is landscape
    // (roughly 2:1) and most of our real graphs (schema, pathway) have
    // MANY same-rank siblings (leaf categories under a few parent
    // classes) — LR stacks those siblings vertically, producing a tall
    // narrow shape that wastes most of a landscape container's width
    // (found live 2026-08-20: the 123-node schema view fit into a sliver
    // in the middle of the card under LR). TB spreads same-rank siblings
    // along X instead, which actually uses a landscape container.
    return {
      name: 'dagre',
      rankDir: 'TB',
      nodeSep: 26,
      rankSep: 70,
      edgeSep: 10,
      animate: false,
      fit: false,
    } as unknown as LayoutOptions;
  }
  if (name === 'concentric') {
    let dist: Map<string, number> | null = null;
    if (concentricFocusId) {
      const root = cy.getElementById(concentricFocusId);
      if (root.nonempty()) {
        dist = new Map();
        cy.elements()
          .bfs({ roots: root, directed: false })
          .path.forEach((ele, i) => {
            if (ele.isNode()) dist!.set(ele.id(), i);
          });
      }
    }
    return {
      name: 'concentric',
      animate: false,
      fit: false,
      minNodeSpacing: 28,
      concentric: (node: NodeSingular) => {
        if (dist && dist.has(node.id())) return 1000 - dist.get(node.id())!;
        return node.degree(false);
      },
      levelWidth: () => 1,
    } as unknown as LayoutOptions;
  }
  // fcose: randomize:false + our deterministic pre-seeded positions
  // (elements.ts) means repeated layouts of the SAME node/edge set settle
  // into the same arrangement instead of reshuffling on every fetch.
  return {
    name: 'fcose',
    quality: 'default',
    randomize: false,
    animate: false,
    fit: false,
    nodeSeparation: 80,
    idealEdgeLength: 90,
  } as unknown as LayoutOptions;
}
