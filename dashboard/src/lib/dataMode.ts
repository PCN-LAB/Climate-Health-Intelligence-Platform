// Plain (non-React) module holding the current real/synthetic demo-mode
// selection. Deliberately NOT React state at its root: the API layer
// (src/api/client.ts and src/components/graph/api.ts) needs to read the
// current mode from inside plain `fetch` wrapper functions that aren't
// components and can't call hooks. React components instead read this
// through src/contexts/DataModeContext.tsx, which wraps this module with
// `useSyncExternalStore` so the UI re-renders when it changes.
//
// Persisted to localStorage so a toggle survives a reload within a demo
// session (desirable — a professor's browser refresh shouldn't silently
// flip back to real). A brand-new browser/incognito session has no stored
// value and defaults to 'real', per the task brief — we never want a
// stale synthetic selection surprising someone opening the app fresh.
import { clearSyntheticError } from './syntheticErrorStore';

export type DataMode = 'real' | 'synthetic';

const STORAGE_KEY = 'chip.dataMode';

function readInitialMode(): DataMode {
  if (typeof window === 'undefined') return 'real';
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    return saved === 'synthetic' ? 'synthetic' : 'real';
  } catch {
    // localStorage unavailable (privacy mode, etc.) — default to real.
    return 'real';
  }
}

let currentMode: DataMode = readInitialMode();
const listeners = new Set<() => void>();

export function getDataMode(): DataMode {
  return currentMode;
}

export function setDataMode(mode: DataMode): void {
  if (mode === currentMode) return;
  currentMode = mode;
  try {
    window.localStorage.setItem(STORAGE_KEY, mode);
  } catch {
    // ignore — persistence is a convenience, not a requirement
  }
  // Switching away from synthetic (or back into it fresh) should clear any
  // stale "synthetic dataset not available" banner from a previous attempt.
  clearSyntheticError();
  listeners.forEach((l) => l());
}

export function subscribeDataMode(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
