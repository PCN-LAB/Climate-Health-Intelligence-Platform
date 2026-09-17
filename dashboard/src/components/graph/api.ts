// Fetch layer for /api/graph* — kept independent from src/api/client.ts
// (shared, edited concurrently by other screens' worker) so this directory
// stays a self-contained, sibling-safe unit per the task's ownership split.
import { useQuery } from '@tanstack/react-query';
import { API_BASE } from '../../config';
import { getDataMode } from '../../lib/dataMode';
import { useDataMode } from '../../contexts/DataModeContext';
import type {
  GraphApiProblem,
  GraphMetaResponse,
  GraphNodeDetail,
  GraphPathResponse,
  GraphResponse,
  GraphSearchResponse,
} from './types';

export class GraphApiError extends Error {
  status: number;
  detail?: string;
  constructor(problem: GraphApiProblem) {
    super(problem.title);
    this.status = problem.status;
    this.detail = problem.detail;
  }
}

function buildUrl(path: string, params?: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams();
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== '') qs.set(k, String(v));
    }
  }
  // Every /api/graph* endpoint also accepts mode=real|synthetic (default
  // real) — see API-CONTRACT.md's "Demo mode" section. Same pattern as
  // src/api/client.ts's buildUrl, kept duplicated deliberately since this
  // file is intentionally independent of that one (see header comment).
  qs.set('mode', getDataMode());
  const query = qs.toString();
  return `${API_BASE}${path}${query ? `?${query}` : ''}`;
}

async function get<T>(path: string, params?: Record<string, string | number | undefined>): Promise<T> {
  const res = await fetch(buildUrl(path, params), { headers: { Accept: 'application/json' } });
  if (!res.ok) {
    let problem: GraphApiProblem = { title: res.statusText, status: res.status };
    try {
      problem = await res.json();
    } catch {
      // keep default
    }
    throw new GraphApiError(problem);
  }
  return res.json() as Promise<T>;
}

export interface GraphQueryParams {
  focus?: string;
  depth?: number;
  district?: string;
  category?: string;
  epiweek?: string;
  /** Comma-joined edge type allowlist (new, additive per KG-VIZ-SPEC). */
  edge_types?: string;
  /** Comma-joined edge type denylist — Explorer defaults this to `REPORTS`
   * so the default view never shows the 40-identical-spokes fan the lead
   * rejected (spec §4.4). */
  exclude_edge_types?: string;
  [key: string]: string | number | undefined;
}

export const graphApi = {
  meta: () => get<GraphMetaResponse>('/graph/meta'),
  graph: (params: GraphQueryParams) => get<GraphResponse>('/graph', params),
  search: (q: string, limit = 20) => get<GraphSearchResponse>('/graph/search', { q, limit }),
  node: (id: string) => get<GraphNodeDetail>(`/graph/node/${encodeURIComponent(id)}`),
  path: (from: string, to: string, maxHops = 4) =>
    get<GraphPathResponse>('/graph/path', { from, to, max_hops: maxHops }),
  /** Not documented in API-CONTRACT.md yet — a sibling worker is adding it
   * per docs/KG-VIZ-SPEC.md §4.1 (the TBox: classes, subClassOf,
   * domain/range, the SKOS bridge). 404s until it ships; SchemaView
   * degrades gracefully and keeps polling (see useSchemaGraph). */
  schema: () => get<GraphResponse>('/graph/schema'),
  /** Per KG-VIZ-SPEC §4.2 (Precipitation → StandingWater →
   * AedesContainerSurveillance → Dengue, observed vs hypothesized). Same
   * 404-until-shipped handling as schema(). */
  pathway: (includeGrounding = false) =>
    // Query params go through buildUrl's `params` arg, not hand-embedded in
    // `path` -- buildUrl always appends its own `?mode=...`/`&mode=...`, so
    // a pre-embedded `?include_grounding=...` here collided into
    // `...?include_grounding=false?mode=real` (a 422, every request) until
    // this fix.
    get<GraphResponse>('/graph/pathway', { include_grounding: includeGrounding ? 'true' : 'false' }),
  /** Per KG-VIZ-SPEC §4.3 — one fact exploded into its SOSA parts. `id` is
   * a raw graph-store local path (e.g. `obs/disease/131907`, `rc/60407`,
   * `gap/disease/101787`). Same 404-until-shipped handling. */
  observation: (id: string) => get<GraphResponse>(`/graph/observation/${encodeURIComponent(id)}`),
};

export { GraphApiError as default };

// ---- react-query hooks ------------------------------------------------

// Every key function takes the current data mode as its last argument —
// each hook below pulls it from useDataMode() so switching real/synthetic
// is treated as a distinct cache entry and triggers a refetch, exactly
// like flipping any other filter.
export const gqk = {
  meta: (mode: string) => ['graph', 'meta', mode] as const,
  graph: (p: GraphQueryParams, mode: string) =>
    [
      'graph',
      'query',
      p.focus ?? '',
      p.depth ?? 1,
      p.district ?? '',
      p.category ?? '',
      p.epiweek ?? '',
      p.edge_types ?? '',
      p.exclude_edge_types ?? '',
      mode,
    ] as const,
  search: (q: string, mode: string) => ['graph', 'search', q, mode] as const,
  node: (id: string | undefined, mode: string) => ['graph', 'node', id ?? '', mode] as const,
  path: (from: string | undefined, to: string | undefined, mode: string) =>
    ['graph', 'path', from ?? '', to ?? '', mode] as const,
  schema: (mode: string) => ['graph', 'schema', mode] as const,
  pathway: (includeGrounding: boolean, mode: string) => ['graph', 'pathway', includeGrounding, mode] as const,
  observation: (id: string | undefined, mode: string) => ['graph', 'observation', id ?? '', mode] as const,
};

export function useGraphMeta() {
  const { mode } = useDataMode();
  return useQuery({ queryKey: gqk.meta(mode), queryFn: graphApi.meta, staleTime: 5 * 60 * 1000 });
}

export function useGraphQuery(opts: GraphQueryParams) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: gqk.graph(opts, mode),
    queryFn: () => graphApi.graph(opts),
    staleTime: 60 * 1000,
    placeholderData: (prev) => prev,
  });
}

export function useGraphSearch(q: string) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: gqk.search(q, mode),
    queryFn: () => graphApi.search(q, 20),
    enabled: q.trim().length >= 2,
    staleTime: 60 * 1000,
  });
}

export function useGraphNode(id: string | undefined) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: gqk.node(id, mode),
    queryFn: () => graphApi.node(id!),
    enabled: Boolean(id),
    staleTime: 60 * 1000,
  });
}

export function useGraphPath(from: string | undefined, to: string | undefined) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: gqk.path(from, to, mode),
    queryFn: () => graphApi.path(from!, to!, 4),
    enabled: Boolean(from && to),
    staleTime: 60 * 1000,
  });
}

/** 404 on a not-yet-deployed endpoint is retried on a slow poll (not an
 * error toast) so the view goes live automatically the moment the sibling
 * worker ships it — "if an endpoint 404s ... do not block" (task brief). */
function isNotFound(e: unknown): boolean {
  return e instanceof GraphApiError && e.status === 404;
}

/** 400 = "Synthetic knowledge graph not available" (mode=synthetic before
 * the synthetic build finishes — see API-CONTRACT.md's Demo mode section).
 * Never retried automatically like a 404 poll would be: it's reported to
 * the global ModeBanner instead (see main.tsx's QueryCache onSettled) and
 * naturally re-fires once the user flips back to real or the synthetic
 * build lands and they retry. */
function isSyntheticUnavailable(e: unknown): boolean {
  return e instanceof GraphApiError && e.status === 400;
}

export function useSchemaGraph() {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: gqk.schema(mode),
    queryFn: graphApi.schema,
    retry: (failureCount, error) =>
      isNotFound(error) || isSyntheticUnavailable(error) ? false : failureCount < 2,
    refetchInterval: (query) => (isNotFound(query.state.error) ? 20_000 : false),
    staleTime: 60 * 1000,
  });
}

export function usePathwayGraph(includeGrounding = false) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: gqk.pathway(includeGrounding, mode),
    queryFn: () => graphApi.pathway(includeGrounding),
    retry: (failureCount, error) =>
      isNotFound(error) || isSyntheticUnavailable(error) ? false : failureCount < 2,
    refetchInterval: (query) => (isNotFound(query.state.error) ? 20_000 : false),
    staleTime: 60 * 1000,
  });
}

export function useObservationGraph(id: string | undefined) {
  const { mode } = useDataMode();
  return useQuery({
    queryKey: gqk.observation(id, mode),
    queryFn: () => graphApi.observation(id!),
    enabled: Boolean(id),
    retry: (failureCount, error) =>
      isNotFound(error) || isSyntheticUnavailable(error) ? false : failureCount < 2,
    staleTime: 60 * 1000,
  });
}
