import { useLocation } from 'react-router-dom';
import { useMeta } from '../../api/queries';
import { formatEpiWeekLabel } from '../../utils/epiweek';
import { SegmentedControl, Switch } from '../ui';
import { useTheme } from '../../theme/ThemeProvider';
import { useDataMode } from '../../contexts/DataModeContext';
import { pageTitleFor } from './nav';

/**
 * Real/synthetic demo-mode toggle. Uses the app's own `Switch` primitive
 * (role="switch", same component the design-theme control already relies
 * on via SegmentedControl) rather than pulling in @carbon/react's `Toggle`
 * directly — AppShell deliberately replaced the @carbon/react UI Shell
 * with this Tailwind kit, so a raw Carbon component here would be visually
 * and architecturally inconsistent with every other header control. See
 * ModeBanner.tsx for the accompanying full-width banner.
 */
function DataModeToggle() {
  const { mode, setMode } = useDataMode();
  return (
    <Switch
      checked={mode === 'synthetic'}
      onChange={(checked) => setMode(checked ? 'synthetic' : 'real')}
      label={mode === 'synthetic' ? 'Synthetic (demo)' : 'Real data'}
    />
  );
}

/** Design-personality toggle (Carbon vs Fluent) — same primitive used on
 * the style guide, now the app's only theme control (the shell no longer
 * carries Carbon's separate white/g100 light-dark toggle: that axis isn't
 * part of the redesign, see App.tsx). */
function DesignThemeToggle() {
  const { theme, setTheme } = useTheme();
  return (
    <SegmentedControl
      aria-label="Design theme"
      value={theme}
      onChange={setTheme}
      options={[
        { value: 'carbon', label: 'Carbon' },
        { value: 'fluent', label: 'Fluent' },
      ]}
    />
  );
}

/** Small "live period" chip — reflects meta.default_epiweek, NEVER the
 * last entry of meta.weeks (that range is climate-only past the newest
 * bulletin and empty of case data — see API-CONTRACT.md's warning and
 * docs/UI-REDESIGN-SPEC.md's closing note). */
function LivePeriodChip() {
  const metaQ = useMeta();
  const week = metaQ.data?.default_epiweek ?? null;
  return (
    <span className="inline-flex items-center gap-1.5 rounded-pill bg-risk-low-wash px-2.5 py-1 text-small font-bold text-risk-low">
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-risk-low" />
      {metaQ.isLoading ? 'Loading…' : week ? `${formatEpiWeekLabel(week)} · live` : 'Live'}
    </span>
  );
}

export default function TopBar() {
  const { pathname } = useLocation();
  const title = pageTitleFor(pathname);

  return (
    <header className="flex h-header flex-none items-center justify-between gap-4 border-b border-border/10 bg-surface px-gutter">
      <h1 className="truncate text-h1 text-ink">{title}</h1>
      <div className="flex flex-none items-center gap-3">
        <LivePeriodChip />
        <DataModeToggle />
        <DesignThemeToggle />
      </div>
    </header>
  );
}
