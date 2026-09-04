// Fetch layer for /api/forecast/* — deliberately independent from
// src/api/client.ts (and does NOT import getDataMode/useDataMode anywhere
// in this directory). Every forecast model is trained on synthetic data
// only right now (see backend/app/modules/forecast/service.py's module
// docstring) — there is nothing for the app's global real/synthetic toggle
// to switch between, so these calls must never vary with it. Mirrors the
// same "self-contained sibling-safe unit" pattern as
// src/components/graph/api.ts, minus the mode param.
import { useQuery } from '@tanstack/react-query';
import { API_BASE } from '../../config';
import type {
  ApiProblem,
  DiseaseForecastResponse,
  ForecastDisease,
  RiskScanResponse,
  ValidationReportResponse,
} from '../../api/types';

export class ForecastApiError extends Error {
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
      if (v !== undefined && v !== '') qs.set(k, String(v));
    }
  }
  const query = qs.toString();
  return `${API_BASE}${path}${query ? `?${query}` : ''}`;
}

async function get<T>(path: string, params?: Record<string, string | number | undefined>): Promise<T> {
  const res = await fetch(buildUrl(path, params), { headers: { Accept: 'application/json' } });
  if (!res.ok) {
    let problem: ApiProblem = { title: res.statusText, status: res.status };
    try {
      problem = await res.json();
    } catch {
      // ignore, use default
    }
    throw new ForecastApiError(problem);
  }
  return res.json() as Promise<T>;
}

export const forecastApi = {
  riskScan: (district?: string, epiweek?: string) =>
    get<RiskScanResponse>('/forecast/risk-scan', { district, epiweek }),
  disease: (category: ForecastDisease, epiweek?: string, horizonWeeks?: number) =>
    get<DiseaseForecastResponse>('/forecast/disease', { category, epiweek, horizon_weeks: horizonWeeks }),
  validation: () => get<ValidationReportResponse>('/forecast/validation'),
};

export function useRiskScan(district: string | undefined, epiweek: string | undefined) {
  return useQuery({
    queryKey: ['forecast-risk-scan', district ?? '', epiweek ?? ''],
    queryFn: () => forecastApi.riskScan(district, epiweek),
    staleTime: 5 * 60 * 1000,
  });
}

export function useDiseaseForecast(category: ForecastDisease, epiweek: string | undefined, horizonWeeks: number) {
  return useQuery({
    queryKey: ['forecast-disease', category, epiweek ?? '', horizonWeeks],
    queryFn: () => forecastApi.disease(category, epiweek, horizonWeeks),
    staleTime: 5 * 60 * 1000,
  });
}

export function useForecastValidation() {
  return useQuery({
    queryKey: ['forecast-validation'],
    queryFn: () => forecastApi.validation(),
    staleTime: Infinity,
  });
}
