import { Link } from 'react-router-dom';
import { Card } from '../ui';
import type { TopItem } from '../../api/types';

interface AlertsCardProps {
  items: TopItem[] | undefined;
  isLoading: boolean;
  categoryLabel: string;
  regionLabel: string;
  epiweekLabel: string;
}

/**
 * Secondary card in the hierarchy (spec §1.4): narrower and quieter than
 * the primary chart card — comfortable density but no navy/hero surface.
 * Sourced from GET /api/top, which per API-CONTRACT.md already excludes
 * any value_status !== 'reported' server-side, so every row here is a
 * real observed count — never a rank-censored or not-reported district
 * dressed up as a ranked value.
 */
export default function AlertsCard({ items, isLoading, categoryLabel, regionLabel, epiweekLabel }: AlertsCardProps) {
  return (
    <Card density="comfortable" className="flex h-full flex-col">
      <Card.Header>
        <div>
          <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">Live intelligence</p>
          <h2 className="text-h2 text-ink">Early-warning alerts</h2>
          <p className="text-small text-ink-muted">
            {categoryLabel} · {regionLabel} · {epiweekLabel}
          </p>
        </div>
      </Card.Header>
      <Card.Body className="flex-1 overflow-y-auto">
        {isLoading && <p className="text-body text-ink-muted">Loading…</p>}
        {!isLoading && (!items || items.length === 0) && (
          <p className="text-body text-ink-muted">
            No districts reported a confirmed value for {categoryLabel} in {regionLabel} this week. That is not the
            same as zero risk — check the map for districts marked rank-censored or not-reported.
          </p>
        )}
        {items && items.length > 0 && (
          <ol className="flex flex-col gap-1">
            {items.map((item, i) => (
              <li key={item.pcode}>
                <Link
                  to={`/district/${item.pcode}`}
                  className="flex items-center justify-between gap-3 rounded px-2 py-1.5 text-body text-ink-2 hover:bg-surface-sunk focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
                >
                  <span className="flex items-center gap-2 truncate">
                    <span className="grid h-5 w-5 flex-none place-items-center rounded bg-surface-sunk text-small font-bold text-muted">
                      {i + 1}
                    </span>
                    <span className="truncate font-semibold">{item.district}</span>
                  </span>
                  <strong className="flex-none tabular-nums">{item.value.toLocaleString()}</strong>
                </Link>
              </li>
            ))}
          </ol>
        )}
      </Card.Body>
      <Card.Footer>
        <Link to="/map" className="text-small font-bold text-accent-ink hover:underline">
          Open full map screen →
        </Link>
      </Card.Footer>
    </Card>
  );
}
