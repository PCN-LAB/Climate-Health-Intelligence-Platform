import type { ReactNode } from 'react';
import Sidebar from './Sidebar';
import TopBar from './TopBar';
import ModeBanner from './ModeBanner';

interface Props {
  children: ReactNode;
}

/**
 * Tailwind app shell: fixed sidebar + fixed top bar, ONE scrolling content
 * region (spec §1.9 — 1360×768 is wide but short, vertical space is the
 * scarce resource, so the shell itself never scrolls). Replaces the old
 * @carbon/react UI Shell (Header/Content/HeaderNavigation) entirely.
 *
 * ModeBanner sits above BOTH the sidebar and the routed content — full
 * shell width, rendered once here rather than per-screen — so the current
 * real/synthetic demo mode is impossible to miss no matter which route is
 * active (see components/layout/ModeBanner.tsx).
 */
export default function AppShell({ children }: Props) {
  return (
    <div data-chip-root className="flex h-dvh min-h-0 flex-col bg-bg text-ink">
      <ModeBanner />
      <div className="flex min-h-0 flex-1">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          <TopBar />
          <main id="chip-main-content" className="min-h-0 flex-1 overflow-y-auto">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
