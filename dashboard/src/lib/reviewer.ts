// Reviewer identity for manual curation. This is attribution, NOT a login:
// the name is sent as X-CHIP-Reviewer and the server only requires the
// approver to differ from the proposer. Plain module + useSyncExternalStore,
// same pattern as dataMode.ts, so fetch wrappers can read it outside React.
import { useSyncExternalStore } from 'react';

const STORAGE_KEY = 'chip.reviewer';

function readInitial(): string {
  try {
    return window.localStorage.getItem(STORAGE_KEY)?.trim() ?? '';
  } catch {
    return '';
  }
}

let current = typeof window === 'undefined' ? '' : readInitial();
const listeners = new Set<() => void>();

export function getReviewer(): string {
  return current;
}

export function setReviewer(name: string): void {
  const next = name.trim();
  if (next === current) return;
  current = next;
  try {
    if (next) window.localStorage.setItem(STORAGE_KEY, next);
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // persistence is a convenience only
  }
  listeners.forEach((l) => l());
}

function subscribe(l: () => void): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}

export function useReviewer(): string {
  return useSyncExternalStore(subscribe, getReviewer, () => '');
}

/** Case/whitespace-insensitive, mirroring the server's four-eyes check. */
export function sameReviewer(a: string, b: string): boolean {
  return a.trim().toLowerCase() === b.trim().toLowerCase();
}
