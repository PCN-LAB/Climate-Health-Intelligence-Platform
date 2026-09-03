import { createContext, useContext, useMemo, useSyncExternalStore, type ReactNode } from 'react';
import { getDataMode, setDataMode, subscribeDataMode, type DataMode } from '../lib/dataMode';

export type { DataMode };

interface DataModeContextValue {
  mode: DataMode;
  setMode: (mode: DataMode) => void;
  toggleMode: () => void;
}

const DataModeContext = createContext<DataModeContextValue | null>(null);

/**
 * Global real/synthetic demo-mode context. Backed by the plain module
 * src/lib/dataMode.ts (not local useState) so the same current-mode value
 * is readable from the API fetch wrappers (src/api/client.ts,
 * src/components/graph/api.ts), which aren't components and can't consume
 * this context directly — they call `getDataMode()` at request time
 * instead. This provider just makes the same value reactive for React
 * components (the header toggle, the mode banner) via
 * `useSyncExternalStore`.
 */
export function DataModeProvider({ children }: { children: ReactNode }) {
  const mode = useSyncExternalStore(subscribeDataMode, getDataMode, () => 'real' as DataMode);

  const value = useMemo<DataModeContextValue>(
    () => ({
      mode,
      setMode: setDataMode,
      toggleMode: () => setDataMode(mode === 'real' ? 'synthetic' : 'real'),
    }),
    [mode],
  );

  return <DataModeContext.Provider value={value}>{children}</DataModeContext.Provider>;
}

export function useDataMode(): DataModeContextValue {
  const ctx = useContext(DataModeContext);
  if (!ctx) {
    throw new Error('useDataMode() must be used within <DataModeProvider>');
  }
  return ctx;
}
