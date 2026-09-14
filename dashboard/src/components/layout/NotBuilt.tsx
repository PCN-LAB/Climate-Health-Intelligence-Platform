import { Link } from 'react-router-dom';
import { Card } from '../ui';

interface NotBuiltProps {
  title: string;
  description?: string;
}

/**
 * Honest placeholder for a route that exists in the sidebar (so navigation
 * always works, per spec) but has no screen behind it yet. Deliberately
 * NOT a broken link and NOT a screen that looks like it has data — it says
 * plainly that nothing is built here, matching the correctness rule that
 * an absent thing must never be dressed up as a present one (docs/
 * UI-REDESIGN-SPEC.md §1: "never a broken link or a fake screen implying
 * data").
 */
export default function NotBuilt({ title, description }: NotBuiltProps) {
  return (
    <div className="flex h-full flex-col gap-4 p-gutter">
      <Card className="flex flex-1 flex-col items-center justify-center gap-3 border-dashed py-16 text-center">
        <span
          aria-hidden="true"
          className="grid h-12 w-12 place-items-center rounded-full border border-border/20 bg-surface-sunk text-h2 text-muted"
        >
          ⚑
        </span>
        <p className="text-h3 text-ink-2">Not built yet</p>
        <p className="max-w-sm text-body text-ink-muted">
          {description ?? `${title} isn't wired up yet. This is an honest placeholder, not a preview of real data.`}
        </p>
        <Link
          to="/"
          className="mt-2 text-small font-bold text-accent-ink underline underline-offset-2 hover:no-underline"
        >
          ← Back to the Dashboard
        </Link>
      </Card>
    </div>
  );
}
