// Tiny non-React subscribable store recording whether the backend just
// refused a `mode=synthetic` request with a 400 ("Synthetic dataset/graph
// not available" — expected while the synthetic-data worker is still
// generating files, see API-CONTRACT.md's Demo mode section). Populated
// from the global QueryCache onSettled hook in main.tsx (so every screen's
// query is covered without each one wiring its own handler), read by
// ModeBanner.tsx via useSyncExternalStore.
const listeners = new Set<() => void>();

export interface SyntheticErrorState {
  hasError: boolean;
  message: string | null;
}

const EMPTY_STATE: SyntheticErrorState = { hasError: false, message: null };

// `useSyncExternalStore` requires getSnapshot() to return a referentially
// stable value between calls unless the underlying state actually
// changed — returning a freshly-allocated object on every call (even one
// that's deep-equal) makes React think the store changed on every render
// and triggers an infinite update loop. So `snapshot` is only ever
// reassigned inside the two mutators below, never rebuilt in the getter.
let snapshot: SyntheticErrorState = EMPTY_STATE;

export function reportSyntheticError(msg: string): void {
  if (snapshot.hasError && snapshot.message === msg) return;
  snapshot = { hasError: true, message: msg };
  listeners.forEach((l) => l());
}

export function clearSyntheticError(): void {
  if (!snapshot.hasError) return;
  snapshot = EMPTY_STATE;
  listeners.forEach((l) => l());
}

export function getSyntheticError(): SyntheticErrorState {
  return snapshot;
}

export function subscribeSyntheticError(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
