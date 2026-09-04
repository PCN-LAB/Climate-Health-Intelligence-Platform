import type { RecoveryValidationResult } from '../../api/types';
import { Card, Pill, type PillTone } from '../ui';
import { useForecastValidation } from './api';

const DISEASE_LABEL: Record<string, string> = {
  dengue: 'Dengue',
  malaria: 'Malaria',
  cholera: 'Cholera (AWD proxy)',
  ari: 'ARI (ALRI <5yrs proxy)',
};

function fmt(n: number | null | undefined, digits = 2): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—';
  return n.toLocaleString(undefined, { maximumFractionDigits: digits });
}

function improvementTone(pct: number): PillTone {
  if (pct > 0) return 'low';
  if (pct < 0) return 'high';
  return 'neutral';
}

function ValidationRow({ r }: { r: RecoveryValidationResult }) {
  const tone = improvementTone(r.rmse_improvement_pct);
  return (
    <div className="rounded-md border border-border/10 bg-surface p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-h3 text-ink">{DISEASE_LABEL[r.disease] ?? r.disease}</h3>
        <Pill tone={tone}>
          {r.rmse_improvement_pct > 0 ? 'Censoring-aware model wins: ' : 'Naive zero-baseline wins: '}
          {fmt(Math.abs(r.rmse_improvement_pct), 1)}% RMSE {r.rmse_improvement_pct > 0 ? 'lower' : 'higher'}
        </Pill>
      </div>
      <p className="mt-1 text-small text-ink-muted">
        Validated against {r.n_censored_validated.toLocaleString()} withheld rank-censored cells (mean true value{' '}
        {fmt(r.mean_true_value_censored_cells, 1)}).
      </p>
      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="rounded bg-surface-sunk px-3 py-2">
          <p className="text-small font-bold uppercase tracking-[0.06em] text-muted">Censoring-aware model</p>
          <p className="text-body text-ink">RMSE {fmt(r.censored_aware_model.rmse)}</p>
          <p className="text-small text-ink-muted">
            Pearson r {fmt(r.censored_aware_model.pearson_r)} · Spearman r {fmt(r.censored_aware_model.spearman_r)}
          </p>
        </div>
        <div className="rounded bg-surface-sunk px-3 py-2">
          <p className="text-small font-bold uppercase tracking-[0.06em] text-muted">Naive: treat as zero</p>
          <p className="text-body text-ink">RMSE {fmt(r.naive_treat_as_zero.rmse)}</p>
          <p className="text-small text-ink-muted">
            {r.naive_treat_as_zero.pearson_r === null && r.naive_treat_as_zero.spearman_r === null
              ? 'Correlation undefined — a constant zero prediction has no defined correlation.'
              : `Pearson r ${fmt(r.naive_treat_as_zero.pearson_r)} · Spearman r ${fmt(r.naive_treat_as_zero.spearman_r)}`}
          </p>
        </div>
      </div>
    </div>
  );
}

export default function ValidationPanel() {
  const validationQ = useForecastValidation();

  return (
    <Card density="comfortable">
      <Card.Header>
        <div>
          <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">Methodology validation</p>
          <h2 className="text-h2 text-ink">Does the censoring correction actually work?</h2>
          <p className="text-small text-ink-muted">
            {validationQ.data?.methodology_note ??
              'Ground-truth recovery validation on synthetic data: the censoring-aware model’s corrected estimate for rank-censored cells, compared against a withheld answer key, vs. a naive “treat as zero” baseline.'}
          </p>
        </div>
      </Card.Header>
      <Card.Body>
        {validationQ.isLoading && <p className="text-body text-ink-muted">Loading…</p>}
        {validationQ.isError && (
          <p className="text-body text-risk-high">
            Failed to load: {String((validationQ.error as Error)?.message ?? validationQ.error)}
          </p>
        )}
        {validationQ.data && (
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
            {validationQ.data.results.map((r) => (
              <ValidationRow key={r.disease} r={r} />
            ))}
          </div>
        )}
      </Card.Body>
    </Card>
  );
}
