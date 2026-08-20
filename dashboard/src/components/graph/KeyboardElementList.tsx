import { edgeId } from './elements';
import type { GraphEdge, GraphNode } from './types';

interface KeyboardElementListProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  selectedId: string | undefined;
  onFocusNode: (id: string) => void;
  onFocusEdge: (id: string, edge: GraphEdge) => void;
}

/**
 * Cytoscape renders to a <canvas> — individual nodes/edges are not DOM
 * elements, so they cannot receive native browser focus. This gives every
 * node and every edge a real, tabbable `<button>` so "detail reachable
 * without a mouse" (task requirement 4) is actually true, not just a
 * canvas `role="application"` wrapper that a screen-reader/keyboard user
 * can't do anything with. Collapsed by default (native <details>) so it
 * doesn't compete visually with the canvas for sighted mouse users.
 */
export function KeyboardElementList({ nodes, edges, selectedId, onFocusNode, onFocusEdge }: KeyboardElementListProps) {
  return (
    <details className="rounded border border-border/15 bg-surface text-small">
      <summary className="cursor-pointer select-none px-2.5 py-1.5 font-bold text-ink-2">
        Browse all elements (keyboard) — {nodes.length} nodes, {edges.length} edges
      </summary>
      <div className="flex max-h-48 flex-col gap-2 overflow-y-auto border-t border-border/10 p-2 md:flex-row">
        <ul className="min-w-0 flex-1">
          {nodes.map((n) => (
            <li key={n.id}>
              <button
                type="button"
                onClick={() => onFocusNode(n.id)}
                aria-current={selectedId === n.id}
                className="w-full truncate rounded-sm px-1.5 py-1 text-left text-ink-2 hover:bg-surface-sunk focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus aria-[current=true]:bg-accent-wash"
              >
                {n.label}
              </button>
            </li>
          ))}
        </ul>
        <ul className="min-w-0 flex-1 border-t border-border/10 pt-1 md:border-l md:border-t-0 md:pl-2 md:pt-0">
          {edges.map((e) => {
            const id = edgeId(e);
            return (
              <li key={id}>
                <button
                  type="button"
                  onClick={() => onFocusEdge(id, e)}
                  aria-current={selectedId === id}
                  className="w-full truncate rounded-sm px-1.5 py-1 text-left text-ink-2 hover:bg-surface-sunk focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus aria-[current=true]:bg-accent-wash"
                >
                  {e.label} <span className="text-muted">({e.type})</span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </details>
  );
}
