import { API_BASE } from '../config';
import { getDataMode } from '../lib/dataMode';
import { getReviewer } from '../lib/reviewer';
import type {
  ApiProblem,
  ApproveResponse,
  CurationCategory,
  CurationDistrict,
  Proposal,
  ProposalCreate,
  ProposalStatusFilter,
  CensoringByCategoryResponse,
  ClimateThresholdOp,
  ClimateThresholdResponse,
  DistrictResponse,
  HealthResponse,
  MapResponse,
  MetaResponse,
  NationalTimeseriesResponse,
  NlpDocumentDetail,
  NlpDocumentsResponse,
  QualityResponse,
  TimeseriesResponse,
  TopResponse,
} from './types';

class ApiError extends Error {
  status: number;
  detail?: string;
  constructor(problem: ApiProblem) {
    super(problem.title);
    this.status = problem.status;
    this.detail = problem.detail;
  }
}

function buildUrl(path: string, params?: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams();
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined) qs.set(k, String(v));
    }
  }
  // Every endpoint accepts mode=real|synthetic (default real) — see
  // API-CONTRACT.md's "Demo mode" section. Centralized here so the
  // real/synthetic toggle applies to every call through this client
  // without touching individual call sites.
  qs.set('mode', getDataMode());
  const query = qs.toString();
  return `${API_BASE}${path}${query ? `?${query}` : ''}`;
}

async function get<T>(path: string, params?: Record<string, string | number | undefined>): Promise<T> {
  const res = await fetch(buildUrl(path, params), {
    headers: { Accept: 'application/json' },
  });
  if (!res.ok) {
    let problem: ApiProblem = { title: res.statusText, status: res.status };
    try {
      problem = await res.json();
    } catch {
      // ignore, use default
    }
    throw new ApiError(problem);
  }
  return res.json() as Promise<T>;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  // POSTs write to the real-mode data and never take mode=. The reviewer
  // name is attribution (not authentication) -- see CURATION-CONTRACT.md.
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      'X-CHIP-Reviewer': getReviewer(),
    },
    body: JSON.stringify(body ?? {}),
  });
  if (!res.ok) {
    let problem: ApiProblem = { title: res.statusText, status: res.status };
    try {
      const j = await res.json();
      // Accept both RFC-7807-ish {title, detail} and FastAPI's {detail}.
      const detail = typeof j.detail === 'string' ? j.detail : j.detail ? JSON.stringify(j.detail) : undefined;
      problem = { title: j.title ?? res.statusText, status: res.status, detail };
    } catch {
      // ignore, use default
    }
    throw new ApiError(problem);
  }
  return res.json() as Promise<T>;
}

export const api = {
  curationDistricts: () => get<CurationDistrict[]>('/curation/districts'),
  curationCategories: () => get<CurationCategory[]>('/curation/categories'),
  proposals: (status: ProposalStatusFilter) => get<Proposal[]>('/curation/proposals', { status }),
  propose: (body: ProposalCreate) => post<Proposal>('/curation/proposals', body),
  approveProposal: (id: string, comment?: string) =>
    post<ApproveResponse>(`/curation/proposals/${encodeURIComponent(id)}/approve`, { comment }),
  rejectProposal: (id: string, comment: string) =>
    post<Proposal>(`/curation/proposals/${encodeURIComponent(id)}/reject`, { comment }),
  withdrawProposal: (id: string) => post<Proposal>(`/curation/proposals/${encodeURIComponent(id)}/withdraw`, {}),
  meta: () => get<MetaResponse>('/meta'),
  // `source` is passed whenever a specific source (not "All") is selected —
  // additive/optional per the concurrent backend contract extension (see
  // API-CONTRACT.md coordination note). A backend that doesn't declare the
  // param yet simply ignores it (FastAPI drops undeclared query params
  // rather than erroring), so this degrades to today's unfiltered response.
  map: (category: string, epiweek: string, source?: string) =>
    get<MapResponse>('/map', { category, epiweek, source }),
  timeseries: (pcode: string, category: string, source?: string) =>
    get<TimeseriesResponse>('/timeseries', { pcode, category, source }),
  district: (pcode: string) => get<DistrictResponse>(`/district/${encodeURIComponent(pcode)}`),
  top: (epiweek: string, category: string, limit = 10, source?: string) =>
    get<TopResponse>('/top', { epiweek, category, limit, source }),
  /** Supplementary, not part of the core contract — see API-CONTRACT.md. */
  nationalTimeseries: (category: string) =>
    get<NationalTimeseriesResponse>('/national-timeseries', { category }),
  /** Global data-quality/provenance report — see types.ts's QualityResponse. */
  quality: () => get<QualityResponse>('/quality'),
  /** Trends screen part B (see API-CONTRACT.md) — new endpoint, not part of
   * the original core contract. */
  climateThreshold: (metric: string, op: ClimateThresholdOp, value: number, epiweek: string, category: string) =>
    get<ClimateThresholdResponse>('/trends/climate-threshold', { metric, op, value, epiweek, category }),
  /** NLP Inspector — see API-CONTRACT.md's "NLP Inspector endpoints". */
  nlpDocuments: (q?: string) => get<NlpDocumentsResponse>('/nlp/documents', { q }),
  nlpDocument: (sourceFile: string, tableIdx: number) =>
    get<NlpDocumentDetail>('/nlp/document', { source_file: sourceFile, table_idx: tableIdx }),
  /** Pipeline Monitor screen — see API-CONTRACT.md's "Pipeline Monitor
   * endpoints". Current build snapshot, not a run-history log. */
  health: () => get<HealthResponse>('/health'),
  censoringByCategory: () => get<CensoringByCategoryResponse>('/pipeline/censoring-by-category'),
};

export { ApiError };
