/** Disease-first: pick a category, see where risk is high and what
 * climate signal explains it. Climate-first: start from a climate
 * condition (framing only for now — see ControlBar.tsx's comment on
 * ACTIVE_SOURCES for why: the live API has no climate-threshold-search
 * endpoint yet, so this flips copy/framing rather than fabricating a
 * second analysis pipeline). */
export type ViewMode = 'disease' | 'climate';
