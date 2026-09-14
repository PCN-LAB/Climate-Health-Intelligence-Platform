import { useTheme } from '../../theme/ThemeProvider';
import { SegmentedControl } from '../ui';
import { ThemeShowcase } from './ThemeShowcase';
import { ContrastTable } from './ContrastTable';

/**
 * Live design-system reference. This is how the project lead judges the
 * two treatments side by side — every token, the type ramp, every
 * primitive, and the WCAG audit results, rendered for real rather than
 * described. Renders both themes simultaneously (each ThemeShowcase sets
 * its own `data-theme`, independent of the app-wide toggle in the header)
 * so nothing has to be clicked back and forth to compare.
 */
export default function StyleGuideScreen() {
  const { theme, setTheme } = useTheme();

  return (
    <div data-chip-root className="mx-auto flex max-w-app flex-col gap-8 px-6 py-6 text-ink">
      <header className="flex flex-col gap-2">
        <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">CHIP design system</p>
        <p className="max-w-2xl text-body text-ink-muted">
          Tailwind 3.4 primitives on top of shared, WCAG-audited semantic tokens. Two switchable
          personalities — <strong>carbon</strong> (IBM Carbon: sharp corners, flat surfaces, dense 8px
          grid) and <strong>fluent</strong> (Fluent 2: soft corners, layered elevation, airier spacing) —
          both consume the same class names, so a screen is written once.
        </p>
        <div className="mt-2 flex items-center gap-3">
          <span className="text-small font-bold uppercase tracking-[0.08em] text-muted">
            App-wide theme (also in the header):
          </span>
          <SegmentedControl
            aria-label="App-wide design theme"
            value={theme}
            onChange={setTheme}
            options={[
              { value: 'carbon', label: 'Carbon' },
              { value: 'fluent', label: 'Fluent' },
            ]}
          />
        </div>
      </header>

      <section aria-labelledby="layout-grid-heading" className="flex flex-col gap-3">
        <h2 id="layout-grid-heading" className="text-h2">
          Layout grid — 1360×768 target
        </h2>
        <p className="max-w-3xl text-body text-ink-muted">
          A small, wide, short viewport — vertical space is the scarce resource. The app shell
          (sidebar + header) is fixed at <code className="rounded bg-surface-sunk px-1">100dvh</code>;
          only the content region scrolls. Nothing is ever clipped — overflow becomes scroll, not loss.
        </p>
        <div className="overflow-x-auto rounded-md border border-border/10">
          <table className="w-full min-w-[640px] border-collapse text-body">
            <thead>
              <tr className="border-b border-border/10 bg-surface-sunk text-left">
                <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Region</th>
                <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Carbon</th>
                <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Fluent</th>
                <th className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted">Scrolls?</th>
              </tr>
            </thead>
            <tbody className="[&>tr]:border-b [&>tr]:border-border/10">
              <tr>
                <td className="px-3 py-2 font-semibold text-ink-2">Sidebar width</td>
                <td className="px-3 py-2 text-ink-muted">232px</td>
                <td className="px-3 py-2 text-ink-muted">264px</td>
                <td className="px-3 py-2 text-ink-muted">Yes, independently, if nav overflows</td>
              </tr>
              <tr>
                <td className="px-3 py-2 font-semibold text-ink-2">Header height</td>
                <td className="px-3 py-2 text-ink-muted">48px</td>
                <td className="px-3 py-2 text-ink-muted">56px</td>
                <td className="px-3 py-2 text-ink-muted">No — fixed</td>
              </tr>
              <tr>
                <td className="px-3 py-2 font-semibold text-ink-2">Content gutter</td>
                <td className="px-3 py-2 text-ink-muted">20px</td>
                <td className="px-3 py-2 text-ink-muted">28px</td>
                <td className="px-3 py-2 text-ink-muted">—</td>
              </tr>
              <tr>
                <td className="px-3 py-2 font-semibold text-ink-2">Card gap</td>
                <td className="px-3 py-2 text-ink-muted">12px</td>
                <td className="px-3 py-2 text-ink-muted">16px</td>
                <td className="px-3 py-2 text-ink-muted">—</td>
              </tr>
              <tr>
                <td className="px-3 py-2 font-semibold text-ink-2">Control height</td>
                <td className="px-3 py-2 text-ink-muted">32px</td>
                <td className="px-3 py-2 text-ink-muted">40px</td>
                <td className="px-3 py-2 text-ink-muted">—</td>
              </tr>
              <tr>
                <td className="px-3 py-2 font-semibold text-ink-2">Main content region</td>
                <td className="px-3 py-2 text-ink-muted" colSpan={2}>
                  <code className="rounded bg-surface-sunk px-1">max-w-app</code> (1680px), centred
                </td>
                <td className="px-3 py-2 text-ink-muted">
                  <strong>Yes</strong> — the only scrolling region, so nav/header read as an app, not a page
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p className="max-w-3xl text-small text-muted">
          Tokens: <code className="rounded bg-surface-sunk px-1">--sidebar-w</code>,{' '}
          <code className="rounded bg-surface-sunk px-1">--header-h</code>,{' '}
          <code className="rounded bg-surface-sunk px-1">--content-gutter</code>,{' '}
          <code className="rounded bg-surface-sunk px-1">--card-gap</code>,{' '}
          <code className="rounded bg-surface-sunk px-1">--control-h</code> in src/styles/tokens.css,
          exposed as Tailwind spacing keys <code className="rounded bg-surface-sunk px-1">sidebar</code>,{' '}
          <code className="rounded bg-surface-sunk px-1">header</code>,{' '}
          <code className="rounded bg-surface-sunk px-1">gutter</code>,{' '}
          <code className="rounded bg-surface-sunk px-1">card-gap</code>,{' '}
          <code className="rounded bg-surface-sunk px-1">control</code>.
        </p>
      </section>

      <section aria-labelledby="contrast-heading" className="flex flex-col gap-3">
        <h2 id="contrast-heading" className="text-h2">
          Contrast audit
        </h2>
        <p className="max-w-3xl text-body text-ink-muted">
          Every semantic text/background pair, computed live from the same tokens the app renders with
          (WCAG relative-luminance formula). Body text targets AAA (7:1); 12px metadata and large/bold UI
          labels target AA-large (4.5:1); non-text focus rings target 3:1 (WCAG&nbsp;1.4.11).
        </p>
        <ContrastTable />
      </section>

      <section aria-labelledby="themes-heading" className="flex flex-col gap-4">
        <h2 id="themes-heading" className="text-h2">
          Tokens, type ramp &amp; primitives — both themes
        </h2>
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <ThemeShowcase theme="carbon" />
          <ThemeShowcase theme="fluent" />
        </div>
      </section>
    </div>
  );
}
