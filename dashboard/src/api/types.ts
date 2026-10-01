// Typed shapes for every CHIP dashboard API response. This file is the
// single source of truth for the contract documented in API-CONTRACT.md —
// keep the two in sync. Both the mock server and the real backend
// (implemented separately by the serving-layer worker) must produce data
// that satisfies these types.

// 'rank_censored' is additive to the core contract (see backend/README.md
// and docs/FINDING-rank-censoring.md): NIH IDSR district tables publish
// only a top-N ranking of categories per table, so a missing cell can mean
// "this district's report didn't rank this category into the published
// table" rather than "no data at all". A cell in this state carries
// value: null and an optional upper_bound (the true value is known to lie
// in [0, upper_bound]) — never a fabricated number.
export type ValueStatus = 'reported' | 'zero' | 'not_reported' | 'rank_censored';

export type CategoryKind = 'disease' | 'syndrome';

export interface Category {
  id: string;
  label: string;
  kind: CategoryKind;
}

export interface ProvinceRef {
  pcode: string;
  name: string;
}

/** One data-source's real reporting window — additive to the core contract
 * (spec Issue C / the backend worker's concurrent `/api/meta` extension).
 * Optional everywhere: the dashboard falls back to `/api/quality`'s real
 * `epiweek_coverage_by_source` (already live) and, failing that, a static
 * table — see src/utils/sources.ts.
 *
 * Verified live shape (2026-08-28, /api/meta.sources): field names are
 * `min_week`/`max_week` (NOT `min_epiweek`/`max_epiweek`), plus
 * `n_districts`, `provinces`, and `scope_label` the backend now computes
 * directly — more authoritative than the client's hardcoded scope-label
 * table in sources.ts, which is kept only as a fallback for when this is
 * absent. */
export interface SourceProvinceCoverage {
  province: string;
  n_districts: number;
}

export interface SourceMeta {
  id: string; // e.g. "NIH", "PITB-DSS", "DHIS", "AJK"
  min_week: string;
  max_week: string;
  n_districts?: number;
  /** Provinces this source actually has rows for, live-computed. */
  provinces?: SourceProvinceCoverage[];
  /** Human scope label computed server-side, e.g. "Punjab Province",
   * "National". Preferred over the client's KNOWN_SOURCES guess. */
  scope_label?: string;
  /** Best default week to open when this source is selected (coverage-aware
   * per ORCHESTRATOR-FINDINGS.md D2). Falls back to max_week when absent. */
  default_epiweek?: string | null;
  n_weeks?: number;
}

/** One contiguous run of epiweeks with NO disease surveillance data from
 * ANY source — additive, live at /api/meta.reporting_gaps (verified
 * 2026-08-28: 8 gaps, largest 2020-W53..2021-W24 at 25 weeks). Some gaps
 * fall *inside* a single source's own [min_week,max_week] span (e.g.
 * 2022-W05..2022-W08 sits inside NIH's 2021-2026 window), so this is
 * strictly more accurate than inferring gaps from source bounds alone —
 * prefer this field when present; src/utils/sources.ts's
 * computeCoverageGaps is the fallback for a backend that hasn't shipped it. */
export interface ReportingGap {
  start_week: string;
  end_week: string;
  n_weeks: number;
}

/** Coverage extents — additive, live at /api/meta.coverage_extents. */
export interface CoverageExtents {
  disease_min_week?: string;
  disease_max_week?: string;
  climate_min_week?: string;
  climate_max_week?: string;
}

/** Per-week detail row — additive, live at /api/meta.weeks_detail. Loosely
 * typed since the dashboard doesn't currently need to iterate this
 * per-week (reporting_gaps is the pre-aggregated view it uses instead);
 * kept here so the field round-trips through MetaResponse without being
 * stripped, and so a future consumer has a typed starting point. */
export interface WeekDetail {
  epiweek: string;
  has_disease?: boolean;
  has_climate?: boolean;
  sources_available?: string[];
  [key: string]: unknown;
}

/** GET /api/meta */
export interface MetaResponse {
  categories: Category[];
  weeks: string[]; // ISO epi-week strings, ascending, e.g. "2026-W01"
  provinces: ProvinceRef[];
  boundary_vintage: string;
  /** Newest epi-week that actually carries reported case values. Clients should open
   *  here rather than on the last entry of `weeks`, which is typically climate-only
   *  and therefore empty of disease data. Optional: the mock server may omit it. */
  default_epiweek?: string | null;
  /** Per-source week bounds/default — additive, may be absent from a backend
   * that hasn't shipped the source split yet. See SourceMeta. */
  sources?: SourceMeta[];
  /** See ReportingGap doc above. */
  reporting_gaps?: ReportingGap[];
  /** See CoverageExtents doc above. */
  coverage_extents?: CoverageExtents;
  /** See WeekDetail doc above. */
  weeks_detail?: WeekDetail[];
}

/** One row of GET /api/map */
export interface MapFeatureValue {
  pcode: string;
  district: string;
  province: string;
  value: number | null;
  value_status: ValueStatus;
  /** Present only when value_status === 'rank_censored': the true value is
   * known to lie in [0, upper_bound]. */
  upper_bound?: number | null;
  /** Additive (backend worker adding this concurrently — see
   * dashboard/API-CONTRACT.md coordination note). District population for
   * the census year the gazetteer carries. `null`/absent means genuinely no
   * census figure exists (e.g. the 4-5 provisional post-2022 split
   * districts) — never treat as 0. Falls back to src/utils/population.ts's
   * client-side lookup (geo/district_gazetteer.csv) when absent. */
  population?: number | null;
  /** Additive. `(value / population) * 100000`, precomputed server-side.
   * `null` whenever `population` is null OR `value` isn't a real number
   * (not reported / rank-censored) — never 0 as a stand-in for "unknown". */
  rate_per_100k?: number | null;
  /** Additive (spec Issue B / pipeline `is_cumulative` column). True when
   * this cell is a year-to-date total (e.g. PITB "Week 1 to Week N" bulletin
   * tables), not a single-week incident count. */
  is_cumulative?: boolean;
  /** First week of the cumulative window, e.g. 1. Defaults to 1 when
   * `is_cumulative` is true but this is absent (every observed PITB
   * cumulative table starts at week 1 of the year). */
  cumulative_start_week?: number | null;
  /** Last week of the cumulative window — normally the epiweek's own week
   * number. Defaults to the current epiweek's week number when absent. */
  cumulative_end_week?: number | null;
}

/** GET /api/map?category=&epiweek= */
export interface MapResponse {
  epiweek: string;
  category: string;
  features: MapFeatureValue[];
}

/** One point of GET /api/timeseries */
export interface TimeseriesPoint {
  epiweek: string;
  week_start: string; // ISO date, Monday of that epi-week
  value: number | null;
  value_status: ValueStatus;
  upper_bound?: number | null;
  precip_sum_mm: number | null;
  temp_mean: number | null;
  /** Additive — see MapFeatureValue's is_cumulative note. */
  is_cumulative?: boolean;
  cumulative_start_week?: number | null;
  cumulative_end_week?: number | null;
}

/** GET /api/timeseries?pcode=&category= */
export interface TimeseriesResponse {
  pcode: string;
  category: string;
  points: TimeseriesPoint[];
}

export interface DistrictCategoryValue {
  id: string;
  label: string;
  value: number | null;
  value_status: ValueStatus;
  upper_bound?: number | null;
  /** Additive — see MapFeatureValue's is_cumulative note. */
  is_cumulative?: boolean;
  cumulative_start_week?: number | null;
  cumulative_end_week?: number | null;
}

export interface DataQualityCounts {
  reported: number;
  zero: number;
  not_reported: number;
  /** Additive — see ValueStatus's 'rank_censored' note. Not present from
   * a mock/contract-only backend; treat as 0 when absent. */
  rank_censored?: number;
}

/** GET /api/district/:pcode */
export interface DistrictResponse {
  pcode: string;
  district: string;
  province: string;
  latest_epiweek: string;
  categories: DistrictCategoryValue[];
  quality: DataQualityCounts;
}

export interface NationalTimeseriesPoint {
  epiweek: string;
  week_start: string;
  total_cases: number;
  districts_reported: number;
  precip_mean_mm: number;
}

/** GET /api/national-timeseries?category= — supplementary endpoint, additive
 * to the core contract (see API-CONTRACT.md "Supplementary endpoints").
 * Powers the Overview screen's national epi curve + climate overlay. */
export interface NationalTimeseriesResponse {
  category: string;
  points: NationalTimeseriesPoint[];
}

export interface TopItem {
  pcode: string;
  district: string;
  value: number;
}

/** GET /api/top?epiweek=&category=&limit= */
export interface TopResponse {
  items: TopItem[];
}

/** climate_dim columns exposed through /api/trends/climate-threshold's
 * `metric` allow-list — kept in sync with
 * backend/app/modules/trends/service.py's ALLOWED_METRICS. */
export type ClimateMetric =
  | 'precip_sum_mm'
  | 'precip_days_gt1mm'
  | 'temp_max_mean'
  | 'temp_min_mean'
  | 'temp_mean'
  | 'rh_mean'
  | 'et0_mean'
  | 'heat_stress_days_ge40c'
  | 'precip_sum_mm_roll4w_sum'
  | 'precip_sum_mm_lag_1w'
  | 'temp_mean_lag_1w'
  | 'precip_sum_mm_lag_2w'
  | 'temp_mean_lag_2w'
  | 'precip_sum_mm_lag_3w'
  | 'temp_mean_lag_3w'
  | 'precip_sum_mm_lag_4w'
  | 'temp_mean_lag_4w';

export type ClimateThresholdOp = 'gt' | 'gte' | 'lt' | 'lte';

/** One row of GET /api/trends/climate-threshold */
export interface ClimateThresholdDistrict {
  pcode: string;
  district: string;
  province: string;
  /** Null when the climate panel has no reading for this district/week
   * (e.g. before the 2020-W53 climate-panel start) — always pairs with
   * meets_condition: false, never coerced to 0. */
  metric_value: number | null;
  meets_condition: boolean;
  value: number | null;
  value_status: ValueStatus;
  upper_bound?: number | null;
}

/** GET /api/trends/climate-threshold?metric=&op=&value=&epiweek=&category= */
export interface ClimateThresholdResponse {
  metric: ClimateMetric;
  op: ClimateThresholdOp;
  value: number;
  epiweek: string;
  category: string;
  districts: ClimateThresholdDistrict[];
}

/** RFC-7807-ish problem shape returned by the mock (and expected of the
 * real backend) on error, kept intentionally minimal. */
export interface ApiProblem {
  title: string;
  status: number;
  detail?: string;
}

/** GET /api/quality — a global data-quality/provenance report, distinct
 * from DistrictResponse['quality'] (which is per-district). Not part of
 * the core API-CONTRACT.md shapes, so this is intentionally loose: only
 * the fields the UI actually reads are named, everything else passes
 * through untyped rather than this file drifting out of sync with a
 * diagnostic endpoint that's allowed to grow. Note `rows_by_value_status`
 * has no `rank_censored` key — that state is a served-layer concept
 * applied per-category at /api/map generation time, not a raw ingested
 * row status (see docs/FINDING-rank-censoring.md). */
export interface QualityResponse {
  rows_total: number;
  rows_by_value_status: {
    // The backend only emits keys with a nonzero count (e.g. synthetic mode
    // has no 'zero' or 'not_reported' rows at all), so every key is optional.
    reported?: number;
    zero?: number;
    not_reported?: number;
    unparsed?: number;
    [key: string]: number | undefined;
  };
  sources?: { note?: string };
  /** Real, already-live per-source reporting-week census (see
   * backend/app/modules/quality/service.py's `coverage` query) — the
   * dashboard's primary source for the source-selector's date bounds until
   * `/api/meta.sources` (SourceMeta[]) ships. Source ids observed live:
   * "NIH", "DHIS", "PITB-DSS", "AJK". */
  epiweek_coverage_by_source?: Array<{
    source: string;
    min_week: string;
    max_week: string;
    n_weeks: number;
    n_rows: number;
  }>;
  /** value_type=count vs rate_pct/ratio breakdown — see
   * pipeline/gold/add_value_type.py. Keys are only emitted when nonzero. */
  rows_by_value_type?: {
    breakdown?: { count?: number; rate_pct?: number; ratio?: number; unknown?: number; [key: string]: number | undefined };
    note?: string;
  };
  /** district_raw -> pcode resolution gaps — see
   * backend/app/modules/quality/service.py. */
  district_matching?: {
    unmatched_distinct_strings?: number;
    unmatched_rows?: number;
    unmatched_list?: Array<{ district_raw: string; source: string | null; province: string | null; rows: number }>;
    note?: string;
  };
  /** category_raw -> canonical category resolution gaps. */
  category_mapping?: {
    distinct_category_raw_total?: number;
    distinct_category_raw_mapped?: number;
    unmapped_distinct_strings?: number;
    unmapped_rows?: number;
    unmapped_top20?: Array<{ category_raw: string; rows: number }>;
    note?: string;
  };
  /** Global rank-censoring rollup (a single total, unlike the per-category
   * breakdown at /api/pipeline/censoring-by-category). */
  rank_censoring?: {
    present_cells?: number;
    not_reported_cells?: number;
    rank_censored_cells?: number;
    nih_tables_considered?: number;
    note?: string;
  };
  [key: string]: unknown;
}

// --- NLP Inspector (backend/app/modules/nlp/) --------------------------
// Bulletin-extraction inspection tooling: one "document" per distinct
// (source_file, table_no) pair in the pipeline's district_mapped table
// (see backend/app/data/build.py's _build_one docstring). Real rows only —
// see API-CONTRACT.md's "NLP Inspector endpoints" section.

/** One row of GET /api/nlp/documents */
export interface NlpDocumentSummary {
  source_file: string;
  /** Selection key with source_file. table_no is display-only. */
  table_idx: number;
  table_no: number;
  table_caption: string | null;
  source: string | null;
  publication_date: string | null;
  total_rows: number;
  /** Rows whose district_raw string didn't match the crosswalk
   * (resolved_pcode is NULL for them) — the quick data-quality signal. */
  unmatched_district_rows: number;
  /** Rows whose category_raw string didn't map to a canonical category
   * (category_id is NULL for them). */
  unmapped_category_rows: number;
  min_epiweek: string | null;
  max_epiweek: string | null;
}

/** GET /api/nlp/documents?mode=&q= */
export interface NlpDocumentsResponse {
  mode: string;
  items: NlpDocumentSummary[];
  total: number;
  /** Non-null only for mode=synthetic — explains why items is empty rather
   * than presenting the synthetic panel's placeholder source_file as if it
   * were a real bulletin document. */
  note: string | null;
}

/** One extracted row of GET /api/nlp/document — a real district_mapped
 * row. resolved_pcode/match_method and canonical_category/category_id are
 * `null` exactly when the pipeline failed to resolve that raw string;
 * never backfilled or guessed client-side. */
export interface NlpExtractedRow {
  district_raw: string;
  province: string | null;
  resolved_pcode: string | null;
  match_method: string | null;
  category_raw: string;
  canonical_category: string | null;
  category_id: string | null;
  value: number | null;
  value_status: string;
  orientation: string | null;
  epiweek_id: string | null;
  table_idx: number;
  src_row: number;
  src_col: number;
  district_cell_row: number | null;
  district_cell_col: number | null;
  category_cell_row: number | null;
  category_cell_col: number | null;
  /** PITB composite: heading prefix that is NOT in the category cell text. */
  category_prefix: string | null;
  value_type: string | null;
}

export interface NlpGridSpan {
  row: number;
  col: number;
  rowspan: number;
  colspan: number;
}

export interface NlpGrid {
  n_rows: number;
  n_cols: number;
  /** Grid rows [0, n_header_rows) are header rows. */
  n_header_rows: number;
  orientation: string | null;
  cells: string[][];
  /** Origin cells only. */
  spans: NlpGridSpan[];
}

export interface NlpDistrictCandidate {
  raw: string;
  resolved_pcode: string | null;
  district_name: string | null;
  match_method: string | null;
  n_rows: number;
}
export interface NlpCategoryCandidate {
  raw: string;
  prefix: string | null;
  canonical_category: string | null;
  category_id: string | null;
  n_rows: number;
}
export interface NlpValueCandidate {
  value: number | null;
  value_status: string | null;
  n_rows: number;
}

export interface NlpOverrideInfo {
  proposal_id: string;
  approved_by: string;
  approved_at: string;
}

export type NlpCellAnnotation =
  | {
      row: number;
      col: number;
      role: 'district';
      raw: string;
      province: string | null;
      resolved_pcode: string | null;
      district_name: string | null;
      match_method: string | null;
      resolved: boolean;
      conflict: boolean;
      n_rows: number;
      /** null when conflict=false; else one entry per distinct resolution. */
      candidates: NlpDistrictCandidate[] | null;
      /** Curation: id of the pending proposal for this cell's key, if any. */
      pending_proposal_id?: string | null;
      /** Curation: set when an approved override produced this resolution. */
      override?: NlpOverrideInfo | null;
      /** Contract v1.1: the crosswalk key, sent verbatim in proposals. null when rows disagree (see keys). */
      key?: DistrictKey | null;
      keys?: (DistrictKey & { n_rows: number })[] | null;
    }
  | {
      row: number;
      col: number;
      role: 'category';
      raw: string;
      prefix: string | null;
      canonical_category: string | null;
      category_id: string | null;
      resolved: boolean;
      conflict: boolean;
      n_rows: number;
      /** null when conflict=false; else one entry per distinct resolution. */
      candidates: NlpCategoryCandidate[] | null;
      pending_proposal_id?: string | null;
      override?: NlpOverrideInfo | null;
      /** Contract v1.1: stored category_raw verbatim (prefix and " [col N]" included). */
      key?: CategoryKey | null;
    }
  | {
      row: number;
      col: number;
      role: 'value';
      value: number | null;
      value_status: string;
      value_type: string | null;
      epiweek_id: string | null;
      /** District AND category of that row both resolved. */
      resolved: boolean;
      conflict: boolean;
      n_rows: number;
      /** null when conflict=false; else one entry per distinct resolution. */
      candidates: NlpValueCandidate[] | null;
    };

export interface NlpStringCount {
  raw: string;
  n_cells: number;
}

export interface NlpResolutionSummary {
  /** Keys are match_method values plus "unmatched". Counts distinct district cells. */
  district_match_methods: Record<string, number>;
  category: { mapped: number; unmapped: number };
  value_status: Record<string, number>;
  unresolved_district_strings: NlpStringCount[];
  unmapped_category_strings: NlpStringCount[];
  conflicts: number;
}

/** GET /api/nlp/document?source_file=&table_idx=&mode= */
export interface NlpDocumentDetail extends NlpDocumentSummary {
  mode: string;
  rows: NlpExtractedRow[];
  /** null only if the sidecar has no entry: fall back to the rows table. */
  grid: NlpGrid | null;
  cell_annotations: NlpCellAnnotation[];
  resolution_summary: NlpResolutionSummary;
}

// --- Pipeline Monitor (backend/app/modules/health/, .../pipeline/) ----
// A live snapshot of the current build, NOT a run-history log — this
// project has no job scheduler, so there is nothing to show but "what the
// currently-loaded dataset looks like right now". See docs/HANDOFF.md and
// dashboard/API-CONTRACT.md's "Demo mode" section.

/** GET /api/health — the current build snapshot (already-live endpoint,
 * unrelated to HTTP liveness checks despite the name). Loosely typed like
 * QualityResponse: only the fields the Pipeline Monitor screen actually
 * reads are named, everything else passes through via the index
 * signature so this stays in sync with a diagnostic endpoint that's
 * allowed to grow independently. `default_epiweek_by_source` keys are
 * whatever sources happened to load for this mode (e.g. real has
 * AJK/ALL/DHIS/NIH/PITB-DSS, synthetic has only ALL/synthetic) — never
 * assume a fixed key set. */
export interface HealthResponse {
  status: string;
  mode: string;
  disease_rows_loaded?: number;
  climate_rows_loaded?: number;
  district_rows_considered?: number;
  district_rows_unmatched_pcode?: number;
  district_rows_unmapped_category?: number;
  fact_cells?: number;
  rank_censored_cells?: number;
  climate_join_matches?: number;
  districts_loaded?: number;
  categories_loaded?: number;
  weeks_loaded?: number;
  build_seconds?: number;
  default_epiweek_by_source?: Record<string, string>;
  [key: string]: unknown;
}

/** One row of GET /api/pipeline/censoring-by-category — see
 * backend/app/modules/pipeline/service.py for the exact methodology.
 * `censoring_rate` is `rank_censored_cells / (rank_censored_cells +
 * reported_cells + zero_cells)`; `not_reported_cells` is a real count but
 * deliberately excluded from that denominator (different epistemic
 * state — see the service module's docstring) and is not guaranteed to be
 * present/nonzero for every category, so treat it (and every count here)
 * as possibly `0`, never assume all four are simultaneously positive. */
export interface CensoringByCategoryItem {
  category_id: string;
  category_label: string;
  reported_cells: number;
  zero_cells: number;
  not_reported_cells: number;
  rank_censored_cells: number;
  /** Null only in principle (a category with all-zero counts is excluded
   * server-side before this can happen) — still optional-chain it. */
  censoring_rate: number | null;
}

/** GET /api/pipeline/censoring-by-category?mode= — sorted by
 * censoring_rate descending. Only categories with at least one cell across
 * the four counts are included; a category never observed at all is
 * omitted rather than shown as 0%. */
export interface CensoringByCategoryResponse {
  mode: string;
  categories: CensoringByCategoryItem[];
}

// ---------------------------------------------------------------------------
// Forecast screen (see dashboard/API-CONTRACT.md "Forecast endpoints" and
// backend/app/modules/forecast/service.py). These endpoints do NOT accept
// mode=real|synthetic — every field here comes from a model trained ONLY on
// synthetic (distorted) data (see DataVintage below), and the forecast API
// client (api/forecastClient.ts) deliberately never reads the global
// DataModeContext toggle. Every numeric field is nullable in principle
// (NaN/inf predictions are sanitized to null server-side, and baseline
// history is frequently absent) — never assume a field is present or
// non-null just because it usually is.

export type ForecastDisease = 'dengue' | 'malaria' | 'cholera' | 'ari';

export interface DataVintage {
  disease_panel: string;
  climate_panel: string;
  /** Always "synthetic (distorted)" right now — surfaced here rather than
   * hardcoded in the UI so a future real-data retrain is reflected the
   * moment the backend serves it, with no frontend change needed. */
  mode: string;
}

export interface ForecastL1Baseline {
  mean: number | null;
  std: number | null;
  n_years: number;
}

export interface ForecastDistrictRef {
  pcode: string;
  district: string;
  province: string;
}

/** One disease's prediction within a risk-scan response. */
export interface RiskScanDiseaseItem {
  disease: ForecastDisease;
  category_raw: string;
  l2_predicted_mean: number | null;
  l1_baseline: ForecastL1Baseline;
  relative_risk_ratio: number | null;
  risk_reference_source: 'district_seasonal_history' | 'disease_typical_level' | null;
  data_vintage: DataVintage;
  risk_rank: number;
}

/** GET /api/forecast/risk-scan?district=&epiweek= */
export interface RiskScanResponse {
  district: ForecastDistrictRef;
  epiweek: string;
  diseases: RiskScanDiseaseItem[];
  available_districts: ForecastDistrictRef[];
  available_epiweeks: string[];
}

export interface DiseaseForecastWeek {
  epiweek: string;
  weeks_ahead: number;
  l2_predicted_mean: number | null;
  l1_baseline_mean: number | null;
}

export interface DiseaseForecastDistrict extends ForecastDistrictRef {
  forecast: DiseaseForecastWeek[];
}

/** GET /api/forecast/disease?category=&epiweek=&horizon_weeks= */
export interface DiseaseForecastResponse {
  disease: ForecastDisease;
  category_raw: string;
  epiweek: string;
  horizon_weeks_requested: number;
  /** May be less than requested near the end of the synthetic climate
   * panel's coverage — never padded/extrapolated, so always defer to this
   * over horizon_weeks_requested when deciding how many weeks to render. */
  horizon_weeks_available: number;
  data_vintage: DataVintage;
  districts: DiseaseForecastDistrict[];
  available_districts: ForecastDistrictRef[];
  available_epiweeks: string[];
}

export interface RecoveryValidationResult {
  disease: ForecastDisease;
  n_censored_validated: number;
  mean_true_value_censored_cells: number;
  censored_aware_model: { pearson_r: number | null; spearman_r: number | null; rmse: number };
  naive_treat_as_zero: { pearson_r: number | null; spearman_r: number | null; rmse: number };
  /** Negative means the naive zero-baseline actually beat the censoring-
   * aware correction for this disease (true for malaria in the current
   * run) — a real, passed-through-unedited result, not filtered to wins. */
  rmse_improvement_pct: number;
}

/** GET /api/forecast/validation */
export interface ValidationReportResponse {
  methodology_note: string;
  results: RecoveryValidationResult[];
}

// --- Manual curation (docs/CURATION-CONTRACT.md, v1) ------------------

export interface CurationDistrict {
  pcode: string;
  name: string;
  province_pcode: string;
  province_name: string;
}
export interface CurationCategory {
  canonical_category: string;
  category_id: string;
  category_kind: string;
}
export type ProposalStatus = 'pending' | 'approved' | 'rejected' | 'withdrawn';
export type ProposalStatusFilter = ProposalStatus | 'all';
export type DistrictKey = { raw_string: string; source: string | null; province_context: string | null };
export type CategoryKey = { reported_label: string };
export type ProposalResolution =
  | { pcode: string }
  | { exclude: true }
  | { canonical_category: string }
  | { out_of_scope: true };
export interface ProposalEvidence {
  source_file: string;
  table_idx: number;
  cell_row: number;
  cell_col: number;
}
export interface Proposal {
  proposal_id: string;
  kind: 'district' | 'category';
  key: DistrictKey | CategoryKey;
  resolution: ProposalResolution;
  evidence: ProposalEvidence;
  status: ProposalStatus;
  proposed_by: string;
  proposed_at: string;
  comment: string;
  decided_by?: string | null;
  decided_at?: string | null;
  decision_comment?: string | null;
  previous: { matched_pcode: string | null; match_method: string | null } | { canonical_category: string | null } | null;
  affected_rows: number;
}
export interface ProposalCreate {
  kind: 'district' | 'category';
  key: DistrictKey | CategoryKey;
  resolution: ProposalResolution;
  evidence: ProposalEvidence;
  comment: string;
  province_mismatch_ack?: boolean;
}
export interface RebuildResult {
  ok: boolean;
  seconds: number;
  error?: string | null;
  before: Record<string, number> | null;
  after: Record<string, number> | null;
}
export interface ApproveResponse {
  proposal: Proposal;
  rebuild: RebuildResult;
}
