import type { StylesheetJson } from './cytoscapeSetup';
import { ALL_EDGE_CLASSES, ALL_NODE_CLASSES, EPISTEMIC_LINE_STYLE, getNodeVisual, resolveColors } from './visualEncoding';
import type { EpistemicStatus } from './types';

export interface BuildStylesheetOptions {
  /** carbon = 2px corner radius, fluent = 8px — read from --radius so the
   * two design themes actually look different here too, not just recolour
   * (task requirement: rebuild the stylesheet on theme change). */
  cornerRadius: number;
  /** 'always' for sparse views (schema, pathway, observation anatomy);
   * 'hover' for dense ones (explorer) — spec §3. */
  edgeLabelMode: 'always' | 'hover';
}

export function buildStylesheet(root: HTMLElement, opts: BuildStylesheetOptions): StylesheetJson {
  const colors = resolveColors(root);
  const sheet: StylesheetJson = [];

  // ---- base node ---------------------------------------------------
  sheet.push({
    selector: 'node',
    style: {
      width: 34,
      height: 34,
      'border-width': 2,
      'border-color': colors.border,
      'border-opacity': 0.35,
      color: colors.ink,
      label: 'data(label)',
      'font-size': 10,
      'font-weight': 600,
      'text-valign': 'bottom',
      'text-halign': 'center',
      'text-margin-y': 5,
      'text-wrap': 'ellipsis',
      'text-max-width': '120px',
      'text-background-color': colors.surface,
      'text-background-opacity': 0.88,
      'text-background-padding': '2px',
      'text-background-shape': 'roundrectangle',
      'corner-radius': `${opts.cornerRadius}px`,
      'overlay-padding': 6,
    },
  });

  for (const cls of ALL_NODE_CLASSES) {
    const v = getNodeVisual(cls);
    const style: Record<string, string | number> = {
      shape: v.shape,
      'background-color': colors.node[cls],
    };
    if (v.isNotAValue) {
      // Spec §5: ReportingGap / RankCensoredObservation must never read as
      // a value, let alone zero — hatched-look dashed border, muted fill,
      // and the label text itself carries a text badge (built into
      // GraphNode.label upstream by the view) so the "not a value" signal
      // survives greyscale AND survives a screen reader (shape+colour are
      // both silent to a screen reader; the label text is not).
      style['border-style'] = 'dashed';
      style['border-width'] = 3;
      style['border-color'] = colors.node[cls];
      style['border-opacity'] = 0.9;
      style['background-opacity'] = 0.45;
    }
    sheet.push({ selector: `node[nodeClass = "${cls}"]`, style });
  }

  sheet.push({
    selector: 'node:selected',
    style: {
      'border-width': 4,
      'border-color': colors.focus,
      'border-opacity': 1,
      'overlay-opacity': 0.12,
      'overlay-color': colors.focus,
    },
  });

  sheet.push({
    selector: 'node.chip-dim',
    style: { opacity: 0.2 },
  });
  sheet.push({
    selector: 'node.chip-highlight',
    style: {
      'border-width': 5,
      'border-color': colors.focus,
      'border-opacity': 1,
    },
  });
  sheet.push({
    selector: 'node.chip-keyboard-focus',
    style: {
      'overlay-opacity': 0.25,
      'overlay-color': colors.focus,
      'overlay-padding': 8,
    },
  });

  // ---- base edge ---------------------------------------------------
  sheet.push({
    selector: 'edge',
    style: {
      width: 'data(widthPx)',
      'curve-style': 'bezier',
      'target-arrow-shape': 'triangle',
      'arrow-scale': 1,
      opacity: 0.85,
      label: opts.edgeLabelMode === 'always' ? 'data(label)' : '',
      'font-size': 8,
      color: colors.inkMuted,
      'text-rotation': 'autorotate',
      'text-background-color': colors.surface,
      'text-background-opacity': 0.85,
      'text-background-padding': '1px',
    },
  });

  for (const cls of ALL_EDGE_CLASSES) {
    sheet.push({
      selector: `edge[edgeClass = "${cls}"]`,
      style: {
        'line-color': colors.edge[cls],
        'target-arrow-color': colors.edge[cls],
      },
    });
  }

  (Object.keys(EPISTEMIC_LINE_STYLE) as EpistemicStatus[]).forEach((status) => {
    sheet.push({
      selector: `edge[epistemicStatus = "${status}"]`,
      style: { 'line-style': EPISTEMIC_LINE_STYLE[status] },
    });
  });

  // ---- statistical significance (CORRELATES_WITH edges only) -----------
  // Opacity, not colour or line-style — those already carry edge_class and
  // epistemic_status (both edges here are "hypothesized" regardless of
  // significance, since neither is directly observed; significance is an
  // orthogonal axis: whether the *statistical test* for this edge came
  // back real). An edge with no `significant` data (every mechanistic
  // edge) matches neither selector and keeps the base edge opacity.
  sheet.push({
    selector: 'edge[type = "CORRELATES_WITH"][significant = "false"]',
    style: { opacity: 0.35 },
  });
  sheet.push({
    selector: 'edge[type = "CORRELATES_WITH"][significant = "true"]',
    style: { opacity: 0.95 },
  });

  if (opts.edgeLabelMode === 'hover') {
    sheet.push({
      selector: 'edge.chip-show-label',
      style: { label: 'data(label)' },
    });
  }

  sheet.push({
    selector: 'edge:selected',
    style: {
      width: 'data(widthPx)',
      'line-color': colors.focus,
      'target-arrow-color': colors.focus,
      opacity: 1,
      label: 'data(label)',
      'z-index': 999,
    },
  });

  sheet.push({ selector: 'edge.chip-dim', style: { opacity: 0.08 } });
  sheet.push({
    selector: 'edge.chip-highlight',
    style: {
      width: 5,
      'line-color': colors.focus,
      'target-arrow-color': colors.focus,
      opacity: 1,
      'z-index': 998,
      label: 'data(label)',
    },
  });

  return sheet;
}
