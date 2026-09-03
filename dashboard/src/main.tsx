import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter } from 'react-router-dom';
import 'maplibre-gl/dist/maplibre-gl.css';
import '@carbon/charts/styles.css';
import './styles/app.scss';
import './styles/tokens.css';
import './styles/tailwind.css';
import { ThemeProvider } from './theme/ThemeProvider';
import { DataModeProvider } from './contexts/DataModeContext';
import { getDataMode } from './lib/dataMode';
import { clearSyntheticError, reportSyntheticError } from './lib/syntheticErrorStore';
import App from './App';

// Duck-typed check: both src/api/client.ts's ApiError and
// src/components/graph/api.ts's GraphApiError carry a numeric `.status`
// from the backend's RFC-7807-flavored error body, without importing
// either class here (this file shouldn't need to know which client threw).
function statusOf(error: unknown): number | undefined {
  if (error && typeof error === 'object' && 'status' in error) {
    const s = (error as { status: unknown }).status;
    if (typeof s === 'number') return s;
  }
  return undefined;
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
  // Global settle hook so every screen's queries — map, timeseries,
  // district, graph/* — are covered by one place that recognizes the
  // "Synthetic dataset/knowledge graph not available" 400 documented in
  // API-CONTRACT.md's Demo mode section, without each screen wiring its
  // own error handling. Surfaced via the ModeBanner (src/lib/
  // syntheticErrorStore.ts), not a crash or a blank screen.
  queryCache: new QueryCache({
    onSettled: (data, error) => {
      if (error && statusOf(error) === 400 && getDataMode() === 'synthetic') {
        const detail = (error as { detail?: string; message?: string }).detail ?? (error as Error).message;
        reportSyntheticError(detail || 'synthetic dataset not built yet');
      } else if (data !== undefined) {
        clearSyntheticError();
      }
    },
  }),
});

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <ThemeProvider>
          <DataModeProvider>
            <App />
          </DataModeProvider>
        </ThemeProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
