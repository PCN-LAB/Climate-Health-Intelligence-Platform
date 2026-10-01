import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from './client';
import { useDataMode } from '../contexts/DataModeContext';
import type { ClimateThresholdOp, ProposalStatusFilter } from './types';

// Every key function takes the current data mode as its last argument —
// each hook below pulls it from useDataMode() so switching real/synthetic
// is treated as a distinct cache entry (no stale cross-mode data shown)
// and triggers a refetch through the mode-aware fetch wrapper in client.ts.
export const qk = {
  meta: (mode: string) => ['meta', mode] as const,
  map: (category: string, epiweek: string, source: string, mode: string) =>
    ['map', category, epiweek, source, mode] as const,
  timeseries: (pcode: string, category: string, source: string, mode: string) =>
    ['timeseries', pcode, category, source, mode] as const,
  district: (pcode: string, mode: string) => ['district', pcode, mode] as const,
  top: (epiweek: string, category: string, limit: number, source: string, mode: string) =>
    ['top', epiweek, category, limit, source, mode] as const,
};

export function useMeta() {
  const { mode } = useDataMode();
  return useQuery({ queryKey: qk.meta(mode), queryFn: api.meta, staleTime: Infinity });
}

/** `source` is optional and additive — see api/client.ts's note. Pass
 * undefined (or omit) for "All sources". */
export function useMap(category: string | undefined, epiweek: string | undefined, source?: string) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: qk.map(category ?? '', epiweek ?? '', source ?? '', mode),
    queryFn: () => api.map(category!, epiweek!, source),
    enabled: Boolean(category && epiweek),
    staleTime: 5 * 60 * 1000,
  });
}

export function useTimeseries(pcode: string | undefined, category: string | undefined, source?: string) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: qk.timeseries(pcode ?? '', category ?? '', source ?? '', mode),
    queryFn: () => api.timeseries(pcode!, category!, source),
    enabled: Boolean(pcode && category),
    staleTime: 5 * 60 * 1000,
  });
}

export function useDistrict(pcode: string | undefined) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: qk.district(pcode ?? '', mode),
    queryFn: () => api.district(pcode!),
    enabled: Boolean(pcode),
    staleTime: 5 * 60 * 1000,
  });
}

export function useTop(epiweek: string | undefined, category: string | undefined, limit = 10, source?: string) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: qk.top(epiweek ?? '', category ?? '', limit, source ?? '', mode),
    queryFn: () => api.top(epiweek!, category!, limit, source),
    enabled: Boolean(epiweek && category),
    staleTime: 5 * 60 * 1000,
  });
}

export function useNationalTimeseries(category: string | undefined) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: ['national-timeseries', category ?? '', mode],
    queryFn: () => api.nationalTimeseries(category!),
    enabled: Boolean(category),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

/** Global data-quality/provenance report (see api/types.ts QualityResponse).
 * Rarely changes within a session — same staleTime treatment as useMeta. */
export function useQuality() {
  const { mode } = useDataMode();
  return useQuery({ queryKey: ['quality', mode], queryFn: api.quality, staleTime: Infinity, retry: false });
}

/** Trends screen part A: one /api/timeseries call per selected district, in
 * parallel (client-side fan-out — see App-brief for the Trends screen: no
 * new backend endpoint needed since /api/timeseries already carries both
 * the disease value and the climate columns per point). */
export function useTimeseriesMany(pcodes: string[], category: string | undefined) {
  const { mode } = useDataMode();
  return useQueries({
    queries: pcodes.map((pcode) => ({
      queryKey: qk.timeseries(pcode, category ?? '', '', mode),
      queryFn: () => api.timeseries(pcode, category!),
      enabled: Boolean(pcode && category),
      staleTime: 5 * 60 * 1000,
    })),
  });
}

/** Trends screen part B: climate-threshold search across all districts for
 * one epiweek/category — see API-CONTRACT.md's new
 * GET /api/trends/climate-threshold. */
export function useClimateThreshold(
  metric: string | undefined,
  op: ClimateThresholdOp | undefined,
  value: number | undefined,
  epiweek: string | undefined,
  category: string | undefined,
) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: ['climate-threshold', metric ?? '', op ?? '', value ?? '', epiweek ?? '', category ?? '', mode],
    queryFn: () => api.climateThreshold(metric!, op!, value!, epiweek!, category!),
    enabled: Boolean(metric && op && value !== undefined && !Number.isNaN(value) && epiweek && category),
    staleTime: 5 * 60 * 1000,
  });
}

/** NLP Inspector document list (see API-CONTRACT.md's "NLP Inspector
 * endpoints"). `q` is an optional free-text filter against
 * source_file/table_caption/source, applied server-side. */
export function useNlpDocuments(q?: string) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: ['nlp-documents', q ?? '', mode],
    queryFn: () => api.nlpDocuments(q),
    staleTime: 5 * 60 * 1000,
  });
}

/** NLP Inspector document detail — every extracted row for one
 * (source_file, table_idx) pair. `retry: false` so a genuine 404 (unknown
 * document) or 400 (mode=synthetic) surfaces immediately rather than
 * retrying a request that will never succeed. */
export function useNlpDocument(sourceFile: string | undefined, tableIdx: number | undefined) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: ['nlp-document', sourceFile ?? '', tableIdx ?? -1, mode],
    queryFn: () => api.nlpDocument(sourceFile!, tableIdx!),
    enabled: Boolean(sourceFile) && tableIdx !== undefined,
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

/** Pipeline Monitor screen: the current build snapshot (see
 * API-CONTRACT.md / api/types.ts HealthResponse). This is a live read of
 * whatever is currently loaded in the backend process, not a history —
 * there is no scheduler/run-log in this project. */
export function useHealth() {
  const { mode } = useDataMode();
  return useQuery({ queryKey: ['health', mode], queryFn: api.health, staleTime: 60 * 1000, retry: false });
}

/** Pipeline Monitor screen: rank-censoring breakdown by category (see
 * backend/app/modules/pipeline/). */
export function useCensoringByCategory() {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: ['censoring-by-category', mode],
    queryFn: api.censoringByCategory,
    staleTime: 60 * 1000,
    retry: false,
  });
}

// --- Manual curation (docs/CURATION-CONTRACT.md) ----------------------

export function useCurationDistricts(enabled = true) {
  return useQuery({ queryKey: ['curation-districts'], queryFn: api.curationDistricts, enabled, staleTime: Infinity, retry: false });
}

export function useCurationCategories(enabled = true) {
  return useQuery({ queryKey: ['curation-categories'], queryFn: api.curationCategories, enabled, staleTime: Infinity, retry: false });
}

export function useProposals(status: ProposalStatusFilter) {
  return useQuery({ queryKey: ['proposals', status], queryFn: () => api.proposals(status), staleTime: 0, retry: false });
}

/** After any decision the document annotations, the document list counts and
 * every proposals listing are stale. */
export function useInvalidateCuration() {
  const qc = useQueryClient();
  return () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ['nlp-document'] }),
      qc.invalidateQueries({ queryKey: ['nlp-documents'] }),
      qc.invalidateQueries({ queryKey: ['proposals'] }),
    ]);
}
