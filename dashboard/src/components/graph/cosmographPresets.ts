// Selectable visual treatments for the Cosmos tab (CosmosView.tsx) — the
// user wants to compare a few distinct "styles" live before deciding which
// one becomes the graph's default look, so each preset lives here as pure
// "look" knobs: background, link/point treatment, physics feel, whether
// nodes cluster by type. NEVER data bindings (points/links/*By columns),
// selection state (focusedPointIndex, highlighted*Indices), or click
// handlers — those stay in CosmographGraph.tsx's base config regardless of
// style, so switching styles never disturbs the shared Selection contract
// the rest of GraphScreen depends on.
import type { CosmographConfig } from '@cosmograph/react';
import type { ResolvedColors } from './visualEncoding';

export type CosmosStyle = 'classic' | 'nebula' | 'cluster' | 'minimal';

export const COSMOS_STYLE_OPTIONS: { value: CosmosStyle; label: string }[] = [
  { value: 'classic', label: 'Classic' },
  { value: 'nebula', label: 'Nebula' },
  { value: 'cluster', label: 'Cluster' },
  { value: 'minimal', label: 'Minimal' },
];

export const COSMOS_STYLE_DESCRIPTIONS: Record<CosmosStyle, string> = {
  classic: 'Balanced spread on the app surface colour — the default tuning.',
  nebula: 'Dark canvas, larger glowing points, looser drift — the "floating in space" look.',
  cluster: 'Same-type nodes pull together into labelled clusters instead of spreading freely.',
  minimal: 'Light, quiet, straight links, labels only on demand — for dense graphs.',
};

/**
 * Pure "look" knobs for one style. Every key here is safe to blanket-apply
 * regardless of the previous style (explicit `undefined` clears a knob a
 * different style had set — e.g. cluster's pointClusterBy — rather than
 * leaving it stuck on).
 *
 * Two settle-time notes, both confirmed live 2026-09-14 (a reported
 * "continuously jittering" graph traced to real, measured causes, not
 * guessed):
 *
 * - simulationFriction: per @cosmograph/cosmos's own doc comment, "0 =
 *   high friction, stops quickly; 1 = no friction, keeps moving" — the
 *   INVERSE of what the name suggests at a glance. The earlier 0.85-0.9
 *   values (near "no friction") kept the layout drifting far longer than
 *   intended.
 * - simulationDecay dominates far more than friction/collision do for
 *   THIS graph's size/density: at the library's own default (1000) the
 *   layout was still visibly settling 10+ seconds after data loaded,
 *   decreasing smoothly but never quite reaching zero. Dropping it an
 *   order of magnitude (~100) made it reach EXACT stillness (0px
 *   measured motion, not just small) about 2 seconds after data loads,
 *   with one clean camera fitView zoom and nothing after.
 */
export function getCosmosStylePreset(style: CosmosStyle, colors: ResolvedColors): Partial<CosmographConfig> {
  switch (style) {
    case 'nebula':
      return {
        backgroundColor: '#05070f',
        curvedLinks: true,
        curvedLinkWeight: 0.9,
        pointSphereShading: true,
        pointSizeScale: 1.2,
        linkOpacity: 0.55,
        linkWidthScale: 1.1,
        simulationRepulsion: 3,
        simulationLinkDistance: 60,
        simulationGravity: 0.02,
        simulationFriction: 0.45,
        simulationDecay: 150,
        scalePointsOnZoom: true,
        showDynamicLabels: true,
        pointClusterBy: undefined,
        simulationCluster: undefined,
        showClusterLabels: false,
      };
    case 'cluster':
      return {
        backgroundColor: colors.surfaceSunk,
        curvedLinks: true,
        curvedLinkWeight: 0.8,
        pointSphereShading: true,
        pointSizeScale: 1,
        linkOpacity: 0.35,
        linkWidthScale: 0.9,
        simulationRepulsion: 1.8,
        simulationLinkDistance: 30,
        simulationGravity: 0.02,
        simulationFriction: 0.35,
        simulationDecay: 120,
        scalePointsOnZoom: false,
        showDynamicLabels: true,
        pointClusterBy: 'nodeClass',
        simulationCluster: 0.7,
        showClusterLabels: true,
        scaleClusterLabels: true,
      };
    case 'minimal':
      return {
        backgroundColor: colors.surface,
        curvedLinks: false,
        pointSphereShading: false,
        pointSizeScale: 0.85,
        linkOpacity: 0.5,
        linkWidthScale: 0.8,
        simulationRepulsion: 1.6,
        simulationLinkDistance: 34,
        simulationGravity: 0.08,
        simulationFriction: 0.25,
        simulationDecay: 80,
        scalePointsOnZoom: false,
        showDynamicLabels: false,
        // showTopLabels defaults to true library-wide — leaving it unset
        // here would keep most points labelled regardless of
        // showDynamicLabels:false, defeating "labels only on demand".
        showTopLabels: false,
        showHoveredPointLabel: true,
        pointClusterBy: undefined,
        simulationCluster: undefined,
        showClusterLabels: false,
      };
    case 'classic':
    default:
      return {
        backgroundColor: colors.surfaceSunk,
        curvedLinks: true,
        curvedLinkWeight: 0.8,
        pointSphereShading: true,
        pointSizeScale: 1,
        linkOpacity: 1,
        linkWidthScale: 1,
        simulationRepulsion: 2.4,
        simulationLinkDistance: 46,
        simulationGravity: 0.05,
        simulationFriction: 0.35,
        simulationDecay: 100,
        scalePointsOnZoom: false,
        showDynamicLabels: true,
        pointClusterBy: undefined,
        simulationCluster: undefined,
        showClusterLabels: false,
      };
  }
}
