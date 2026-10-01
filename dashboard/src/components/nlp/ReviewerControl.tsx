import { useState } from 'react';
import { setReviewer, useReviewer } from '../../lib/reviewer';
import { Button } from '../ui';

/** "Reviewing as" control. Attribution only -- see CURATION-CONTRACT.md. */
export default function ReviewerControl() {
  const name = useReviewer();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState('');
  const showInput = editing || !name;

  const commit = () => {
    if (!draft.trim()) return;
    setReviewer(draft);
    setEditing(false);
  };

  return (
    <div className="flex flex-col gap-1 rounded-md border border-border/10 bg-surface-alt/40 px-3 py-2" data-testid="reviewer-control">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-small font-black uppercase tracking-[0.08em] text-muted">Reviewing as:</span>
        {showInput ? (
          <>
            <label className="sr-only" htmlFor="reviewer-name">
              Reviewer name
            </label>
            <input
              id="reviewer-name"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && commit()}
              placeholder="Your name"
              autoComplete="off"
              className="h-8 w-44 rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
            />
            <Button size="sm" variant="primary" onClick={commit} disabled={!draft.trim()}>
              Set name
            </Button>
            {name && (
              <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
                Cancel
              </Button>
            )}
          </>
        ) : (
          <>
            <span className="text-body font-semibold text-ink" data-testid="reviewer-name">
              {name}
            </span>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setDraft(name);
                setEditing(true);
              }}
            >
              Change
            </Button>
          </>
        )}
      </div>
      <p className="text-small text-ink-muted">
        This is attribution, not a login: approval just requires a different name than the proposer&apos;s.
        {!name && ' Set a name to propose, approve or reject.'}
      </p>
    </div>
  );
}
