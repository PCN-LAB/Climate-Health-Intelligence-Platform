import { useSyncExternalStore } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useDataMode } from '../../contexts/DataModeContext';
import {
  getSyntheticError,
  subscribeSyntheticError,
  clearSyntheticError,
} from '../../lib/syntheticErrorStore';

const EMPTY_ERROR_STATE = { hasError: false, message: null as string | null };

/**
 * Persistent, app-shell-level colour banner tied to the current real/
 * synthetic demo mode — rendered once above the routed content (AppShell),
 * so it shows on the map, timeseries, district and graph screens alike
 * without being duplicated per-page. See API-CONTRACT.md's "Demo mode"
 * section for exactly what each mode means.
 */
export default function ModeBanner() {
  const { mode, setMode } = useDataMode();
  const queryClient = useQueryClient();
  const errState = useSyncExternalStore(subscribeSyntheticError, getSyntheticError, () => EMPTY_ERROR_STATE);

  if (mode === 'synthetic' && errState.hasError) {
    return (
      <div
        role="alert"
        className="flex flex-none flex-wrap items-center justify-between gap-2 border-b border-risk-high/30 bg-risk-high-wash px-gutter py-1.5 text-small font-semibold text-risk-high"
      >
        <span>
          Synthetic demo data isn&apos;t ready yet — the backend is still generating it
          {errState.message ? ` (${errState.message})` : ''}. Retry once it finishes, or switch back to
          real data.
        </span>
        <span className="flex flex-none items-center gap-3">
          <button
            type="button"
            className="rounded-sm px-2 py-0.5 underline underline-offset-2 hover:no-underline"
            onClick={() => {
              clearSyntheticError();
              queryClient.invalidateQueries();
            }}
          >
            Retry
          </button>
          <button
            type="button"
            className="rounded-sm px-2 py-0.5 underline underline-offset-2 hover:no-underline"
            onClick={() => setMode('real')}
          >
            Switch to real data
          </button>
        </span>
      </div>
    );
  }

  if (mode === 'synthetic') {
    return (
      <div className="flex-none border-b border-risk-low/30 bg-risk-low-wash px-gutter py-1.5 text-small font-semibold text-risk-low">
        Synthetic demo data — shows the platform with complete data coverage. Not real surveillance
        data.
      </div>
    );
  }

  return (
    <div className="flex-none border-b border-risk-med/30 bg-risk-med-wash px-gutter py-1.5 text-small font-semibold text-risk-med">
      Real data — known coverage gaps (rank-censoring, unreported cells). Team is actively sourcing more
      complete data.
    </div>
  );
}
