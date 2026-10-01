import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { api } from '../../api/client';
import { useCurationDistricts, useInvalidateCuration, useProposals } from '../../api/queries';
import type { ApproveResponse, Proposal, ProposalEvidence, ProposalStatus, ProposalStatusFilter } from '../../api/types';
import { sameReviewer, useReviewer } from '../../lib/reviewer';
import { Button, Pill, Select, type PillTone } from '../ui';
import { describePrevious, describeResolution, errorText, formatWhen, keyText } from './curationFormat';

const statusTone: Record<ProposalStatus, PillTone> = { pending: 'info', approved: 'low', rejected: 'high', withdrawn: 'neutral' };

function RebuildPanel({ result, onDismiss }: { result: ApproveResponse; onDismiss: () => void }) {
  const { rebuild, proposal } = result;
  const keys = Array.from(new Set([...Object.keys(rebuild.before ?? {}), ...Object.keys(rebuild.after ?? {})]));
  return (
    <section
      aria-label="Approval result"
      data-testid="rebuild-result"
      className="flex flex-col gap-2 rounded-md border border-border/10 bg-surface-alt/40 p-3"
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-body font-semibold text-ink-2">
          Approved {proposal.proposal_id}. {rebuild.ok ? `Data rebuilt in ${rebuild.seconds.toFixed(1)} s.` : 'Approval recorded, but the data did not refresh.'}
        </p>
        <Button size="sm" variant="ghost" onClick={onDismiss}>
          Dismiss
        </Button>
      </div>
      {!rebuild.ok && (
        <p role="alert" className="rounded-md border border-risk-med/40 bg-risk-med-wash px-3 py-2 text-body text-risk-med">
          ▲ Warning: the approval is recorded in the ledger, but the rebuild failed ({rebuild.error ?? 'no error given'}). The old data is still being
          served, so cells and dashboards will not show this change until a rebuild succeeds.
        </p>
      )}
      {rebuild.ok && keys.length > 0 && (
        <table className="w-full max-w-md text-small">
          <thead>
            <tr className="text-left text-muted">
              <th className="py-0.5 font-bold">Stat</th>
              <th className="py-0.5 text-right font-bold">Before</th>
              <th className="py-0.5 text-right font-bold">After</th>
              <th className="py-0.5 text-right font-bold">Change</th>
            </tr>
          </thead>
          <tbody>
            {keys.map((k) => {
              const b = rebuild.before?.[k];
              const a = rebuild.after?.[k];
              const d = a !== undefined && b !== undefined ? a - b : null;
              return (
                <tr key={k} className="border-t border-border/10 text-ink-2">
                  <td className="py-0.5">{k.replace(/_/g, ' ')}</td>
                  <td className="py-0.5 text-right tabular-nums">{b ?? '–'}</td>
                  <td className="py-0.5 text-right tabular-nums">{a ?? '–'}</td>
                  <td className="py-0.5 text-right font-semibold tabular-nums">{d === null ? '–' : d > 0 ? `+${d}` : d}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}

function ProposalCard({
  p,
  onApproved,
  onOpenEvidence,
}: {
  p: Proposal;
  onApproved: (r: ApproveResponse) => void;
  onOpenEvidence: (e: ProposalEvidence) => void;
}) {
  const reviewer = useReviewer();
  const districts = useCurationDistricts().data;
  const invalidate = useInvalidateCuration();
  const [comment, setComment] = useState('');
  const [confirming, setConfirming] = useState(false);
  const isProposer = sameReviewer(reviewer, p.proposed_by);

  const approve = useMutation({
    mutationFn: () => api.approveProposal(p.proposal_id, comment.trim() || undefined),
    onSuccess: async (r) => {
      onApproved(r);
      await invalidate();
    },
  });
  const reject = useMutation({
    mutationFn: () => api.rejectProposal(p.proposal_id, comment.trim()),
    onSuccess: () => invalidate(),
  });
  const withdraw = useMutation({
    mutationFn: () => api.withdrawProposal(p.proposal_id),
    onSuccess: () => invalidate(),
  });
  const err = approve.error ?? reject.error ?? withdraw.error;
  const busy = approve.isPending || reject.isPending || withdraw.isPending;
  const pending = p.status === 'pending';
  const blockReason = !reviewer
    ? 'Set your reviewer name to approve or reject.'
    : isProposer
      ? 'You proposed this, so a different reviewer must approve or reject it.'
      : null;

  return (
    <li data-testid="proposal-card" data-proposal-id={p.proposal_id} className="flex flex-col gap-2 rounded-md border border-border/10 bg-surface p-3">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-small font-bold text-muted">{p.proposal_id}</span>
        <Pill tone="neutral">{p.kind}</Pill>
        <Pill tone={statusTone[p.status]}>{p.status}</Pill>
        <span className="text-small text-ink-muted">{p.affected_rows} affected row{p.affected_rows === 1 ? '' : 's'}</span>
      </div>
      <p className="text-body text-ink-2">
        <code className="rounded bg-surface-sunk px-1 text-small">{keyText(p.key)}</code>
      </p>
      <p className="text-body text-ink-2">
        <span className="text-ink-muted">{describePrevious(p, districts)}</span> <span aria-hidden="true">→</span>
        <span className="sr-only">changed to</span> <b>{describeResolution(p.resolution, districts)}</b>
      </p>
      <p className="text-small text-ink-muted">
        Proposed by <b>{p.proposed_by}</b>, {formatWhen(p.proposed_at)}
      </p>
      <p className="whitespace-pre-wrap rounded bg-surface-alt/60 px-2 py-1 text-body text-ink-2">&ldquo;{p.comment}&rdquo;</p>
      {!pending && p.decided_by && (
        <p className="text-small text-ink-muted">
          {p.status} by <b>{p.decided_by}</b>, {formatWhen(p.decided_at)}
          {p.decision_comment ? `: "${p.decision_comment}"` : ''}
        </p>
      )}
      <div>
        <Button size="sm" variant="ghost" onClick={() => onOpenEvidence(p.evidence)}>
          Open cell: {p.evidence.source_file}, row {p.evidence.cell_row}, col {p.evidence.cell_col}
        </Button>
      </div>
      {pending && (
        <div className="flex flex-col gap-2 border-t border-border/10 pt-2">
          {blockReason && (
            <p className="text-small text-ink-muted" data-testid="block-reason">
              {blockReason}
            </p>
          )}
          <input
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            aria-label={`Decision comment for ${p.proposal_id}`}
            placeholder="Decision comment (required to reject)"
            className="h-8 w-full rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
          />
          <div className="flex flex-wrap items-center gap-2">
            {confirming ? (
              <span className="inline-flex items-center gap-2 rounded-md bg-accent-wash px-2 py-1" role="group" aria-label="Confirm approval">
                <span className="text-small font-semibold text-accent-ink">Approve and rebuild?</span>
                <Button size="sm" variant="primary" disabled={busy} loading={approve.isPending} onClick={() => { approve.mutate(); setConfirming(false); }}>
                  Yes, approve
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirming(false)}>
                  Cancel
                </Button>
              </span>
            ) : (
              <Button size="sm" variant="primary" disabled={Boolean(blockReason) || busy} loading={approve.isPending} onClick={() => setConfirming(true)}>
                Approve
              </Button>
            )}
            <Button
              size="sm"
              variant="danger"
              disabled={Boolean(blockReason) || busy || !comment.trim()}
              loading={reject.isPending}
              onClick={() => reject.mutate()}
              title={!comment.trim() ? 'Enter a comment to reject' : undefined}
            >
              Reject
            </Button>
            {isProposer && (
              <Button size="sm" variant="secondary" disabled={busy} loading={withdraw.isPending} onClick={() => withdraw.mutate()}>
                Withdraw
              </Button>
            )}
          </div>
          {err && (
            <p role="alert" data-testid="decision-error" className="rounded-md border border-risk-high/40 bg-risk-high-wash px-3 py-2 text-body text-risk-high">
              {errorText(err)}
            </p>
          )}
        </div>
      )}
    </li>
  );
}

export default function ReviewQueue({ onOpenEvidence }: { onOpenEvidence: (e: ProposalEvidence) => void }) {
  const [status, setStatus] = useState<ProposalStatusFilter>('pending');
  const [result, setResult] = useState<ApproveResponse | null>(null);
  const q = useProposals(status);

  return (
    <div className="flex min-h-0 flex-col gap-3" data-testid="review-queue">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <Select
          label="Status"
          value={status}
          onChange={(e) => setStatus(e.target.value as ProposalStatusFilter)}
          options={['pending', 'approved', 'rejected', 'withdrawn', 'all'].map((s) => ({ value: s, label: s }))}
        />
        <p className="text-small text-ink-muted">Approving rewrites the override files and rebuilds the data, which can take a few seconds.</p>
      </div>
      {result && <RebuildPanel result={result} onDismiss={() => setResult(null)} />}
      {q.isLoading && <p className="text-body text-ink-muted">Loading proposals…</p>}
      {q.isError && <p className="text-body text-risk-high">Failed to load proposals. {errorText(q.error)}</p>}
      {q.data && q.data.length === 0 && <p className="text-body text-ink-muted">No {status === 'all' ? '' : status} proposals.</p>}
      <ul className="flex flex-col gap-2">
        {q.data?.map((p) => (
          <ProposalCard key={p.proposal_id} p={p} onApproved={setResult} onOpenEvidence={onOpenEvidence} />
        ))}
      </ul>
    </div>
  );
}
