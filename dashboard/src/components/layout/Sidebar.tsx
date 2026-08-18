import { Link, useLocation } from 'react-router-dom';
import { useMemo } from 'react';
import { useMeta } from '../../api/queries';
import { ANALYTICS_NAV, DASHBOARD_ITEM, MAP_ITEM, RESEARCH_NAV, type NavItem } from './nav';
import { DashboardIcon, LogoMark, NAV_ICONS } from './icons';
import { cn } from '../ui/cn';

function NavLink({ item, active }: { item: NavItem; active: boolean }) {
  const Icon = NAV_ICONS[item.id] ?? DashboardIcon;
  return (
    <Link
      to={item.href}
      // Active state is never colour-alone: a filled icon chip AND a left
      // rail bar AND bold text all change together (spec: "Active item
      // clearly marked (not by colour alone)").
      aria-current={active ? 'page' : undefined}
      className={cn(
        'group relative flex items-center gap-2.5 rounded-md px-3 py-2 text-body font-semibold transition-colors duration-DEFAULT ease-DEFAULT',
        'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
        active ? 'bg-accent-wash text-accent-ink' : 'text-ink-muted hover:bg-surface-sunk hover:text-ink-2',
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          'absolute left-0 top-1/2 h-4 w-[3px] -translate-y-1/2 rounded-r bg-accent-ink transition-opacity duration-DEFAULT',
          active ? 'opacity-100' : 'opacity-0',
        )}
      />
      <Icon className={cn('h-4 w-4 flex-none', active ? 'text-accent-ink' : 'text-muted group-hover:text-ink-2')} />
      <span>{item.label}</span>
      {!item.built && (
        <span className="ml-auto rounded-pill bg-surface-sunk px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-[0.06em] text-muted">
          Soon
        </span>
      )}
    </Link>
  );
}

function NavGroup({ label, items, pathname }: { label: string; items: NavItem[]; pathname: string }) {
  return (
    <nav aria-label={label} className="flex flex-col gap-0.5">
      <p className="px-3 pb-1 pt-3 text-small font-black uppercase tracking-[0.08em] text-muted">{label}</p>
      {items.map((item) => (
        <NavLink
          key={item.id}
          item={item}
          active={pathname === item.href || pathname.startsWith(`${item.href}/`)}
        />
      ))}
    </nav>
  );
}

/** A 40-point sparkline of "system healthy" noise — decorative, seeded so
 * it renders identically every time rather than jittering on re-render. */
function statusSpark(): string {
  let seed = 7;
  const points = Array.from({ length: 42 }, (_, i) => {
    seed = (seed * 1103515245 + 12345) % 2147483648;
    const n = seed / 2147483648;
    const spike = i % 11 === 0 ? n * 14 : n * 5;
    return `${((i / 41) * 100).toFixed(1)},${(26 - spike).toFixed(1)}`;
  });
  return points.join(' ');
}

const SPARK_POINTS = statusSpark();

function DataPeriodCard() {
  const metaQ = useMeta();
  const label = useMemo(() => {
    if (!metaQ.data) return null;
    const dw = metaQ.data.default_epiweek;
    if (dw) return dw;
    const weeks = metaQ.data.weeks;
    return weeks.length ? weeks[weeks.length - 1] : null;
  }, [metaQ.data]);

  return (
    <div className="flex flex-col gap-1 rounded-md border border-border/10 bg-surface-sunk p-3">
      <span className="text-small font-bold uppercase tracking-[0.08em] text-muted">Data period</span>
      <span className="text-body font-bold text-ink-2">
        {metaQ.isLoading ? 'Loading…' : label ? label : '—'}
      </span>
      {metaQ.data && (
        <span className="text-small text-muted">
          {metaQ.data.weeks[0]} – {metaQ.data.weeks[metaQ.data.weeks.length - 1]}
        </span>
      )}
    </div>
  );
}

function SystemStatusCard() {
  const metaQ = useMeta();
  const ok = metaQ.isSuccess;
  const failed = metaQ.isError;
  return (
    <div className="relative flex flex-col gap-1 overflow-hidden rounded-md border border-border/10 bg-surface-sunk p-3">
      <span className="flex items-center gap-1.5 text-small font-bold uppercase tracking-[0.08em] text-muted">
        <span
          aria-hidden="true"
          className={cn(
            'h-1.5 w-1.5 rounded-full',
            ok ? 'bg-risk-low' : failed ? 'bg-risk-high' : 'bg-muted',
          )}
        />
        System status
      </span>
      <span className={cn('text-body font-bold', failed ? 'text-risk-high' : 'text-ink-2')}>
        {failed ? 'API unreachable' : ok ? 'All systems operational' : 'Checking…'}
      </span>
      <svg
        viewBox="0 0 100 30"
        preserveAspectRatio="none"
        aria-hidden="true"
        className="mt-1 h-6 w-full text-accent-light"
      >
        <polyline points={SPARK_POINTS} fill="none" stroke="currentColor" strokeWidth={1.2} />
      </svg>
    </div>
  );
}

export default function Sidebar() {
  const { pathname } = useLocation();

  return (
    <aside className="flex h-full w-sidebar flex-none flex-col border-r border-border/10 bg-surface">
      <Link to="/" className="flex items-center gap-2.5 border-b border-border/10 px-4 py-4">
        <span className="grid h-8 w-8 flex-none place-items-center rounded-md bg-accent-ink text-white">
          <LogoMark className="h-[18px] w-[18px]" />
        </span>
        <span className="flex flex-col leading-tight">
          <strong className="text-h3 text-ink">CHIP</strong>
          <small className="text-small text-ink-muted">Climate &amp; Health Intelligence Platform</small>
        </span>
      </Link>

      <div className="flex flex-1 flex-col gap-1 overflow-y-auto px-2 py-2">
        <nav aria-label="Main" className="flex flex-col gap-0.5">
          <NavLink item={DASHBOARD_ITEM} active={pathname === '/'} />
          <NavLink item={MAP_ITEM} active={pathname.startsWith('/map')} />
        </nav>
        <NavGroup label="Analytics" items={ANALYTICS_NAV} pathname={pathname} />
        <NavGroup label="Research" items={RESEARCH_NAV} pathname={pathname} />
      </div>

      <div className="flex flex-col gap-2 border-t border-border/10 p-2">
        <DataPeriodCard />
        <SystemStatusCard />
      </div>
    </aside>
  );
}
