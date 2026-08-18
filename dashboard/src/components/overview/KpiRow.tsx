import { Stat } from '../ui';

export interface OverviewKpis {
  reportedCases: number;
  districtsReported: number;
  districtsTotal: number;
  rankCensored: number;
  notReported: number;
}

interface KpiRowProps {
  kpis: OverviewKpis | null;
  categoryLabel: string;
}

/**
 * Tertiary in the card hierarchy (spec §1.4): compact, uniform, four
 * tiles. Deliberately surfaces ALL FOUR missing-data states as their own
 * numbers (reported / not_reported / rank_censored, plus the reporting
 * ratio) rather than collapsing "no known number" into one bucket — the
 * whole point of docs/FINDING-rank-censoring.md is that rank-censored and
 * not-reported are different epistemic states and conflating them was the
 * bug this platform exists to fix. Nothing here is ever a fabricated 0:
 * `reportedCases` sums only 'reported'/'zero' rows (both are real
 * observations), and the other three tiles are literal counts, not
 * inferred values.
 */
export function KpiRow({ kpis, categoryLabel }: KpiRowProps) {
  return (
    <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
      <Stat
        label={`${categoryLabel} cases reported`}
        value={kpis ? kpis.reportedCases.toLocaleString() : '—'}
        baseline="this epi-week, summed over reported + zero districts only"
      />
      <Stat
        label="Districts reporting"
        value={kpis ? `${kpis.districtsReported}/${kpis.districtsTotal}` : '—'}
        baseline="a real value this week"
      />
      <Stat
        label="Rank-censored"
        value={kpis ? kpis.rankCensored.toLocaleString() : '—'}
        tone={kpis && kpis.rankCensored > 0 ? 'up-bad' : 'neutral'}
        baseline="reported, but truncated out of the source table"
      />
      <Stat
        label="Not reported"
        value={kpis ? kpis.notReported.toLocaleString() : '—'}
        tone="neutral"
        baseline="no bulletin data this week"
      />
    </div>
  );
}
