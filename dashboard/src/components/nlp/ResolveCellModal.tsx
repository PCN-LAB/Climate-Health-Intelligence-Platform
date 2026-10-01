import { useMemo, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { api } from '../../api/client';
import {
  useCurationCategories,
  useCurationDistricts,
  useInvalidateCuration,
  useProposals,
} from '../../api/queries';
import type {
  CategoryKey,
  DistrictKey,
  NlpCellAnnotation,
  Proposal,
  ProposalCreate,
  ProposalResolution,
} from '../../api/types';
import { useReviewer } from '../../lib/reviewer';
import { Button, Modal, Pill, cn } from '../ui';
import { describeResolution, errorText, formatWhen, keyText } from './curationFormat';

export interface ResolveTarget {
  ann: Extract<NlpCellAnnotation, { role: 'district' | 'category' }>;
  sourceFile: string;
  tableIdx: number;
}

type Choice = { id: string; label: string; hint?: string; resolution: ProposalResolution; pcode?: string; province?: string };

function OptionPicker({
  label,
  options,
  value,
  onChange,
  search,
  onSearch,
  extra,
}: {
  label: string;
  options: Choice[];
  value: string | null;
  onChange: (id: string) => void;
  search: string;
  onSearch: (s: string) => void;
  extra?: Choice[];
}) {
  const needle = search.trim().toLowerCase();
  const shown = options.filter((o) => !needle || `${o.label} ${o.hint ?? ''}`.toLowerCase().includes(needle));
  const row = (o: Choice) => (
    <li key={o.id}>
      <button
        type="button"
        role="option"
        aria-selected={value === o.id}
        onClick={() => onChange(o.id)}
        className={cn(
          'flex w-full items-center justify-between gap-2 rounded-none border-0 border-b border-border/10 px-3 py-1.5 text-left text-body outline-none',
          'focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-focus',
          value === o.id ? 'bg-accent-wash font-semibold text-accent-ink' : 'bg-surface text-ink-2 hover:bg-surface-sunk',
        )}
      >
        <span>
          {value === o.id && <span aria-hidden="true">✓ </span>}
          {o.label}
        </span>
        {o.hint && <span className="text-small text-ink-muted">{o.hint}</span>}
      </button>
    </li>
  );
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-small font-bold uppercase tracking-[0.08em] text-muted" htmlFor={`picker-${label}`}>
        {label}
      </label>
      <input
        id={`picker-${label}`}
        type="search"
        value={search}
        onChange={(e) => onSearch(e.target.value)}
        placeholder="Type to filter…"
        className="h-8 w-full rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
      />
      <ul role="listbox" aria-label={label} className="max-h-40 overflow-auto rounded border border-border/20 bg-surface">
        {extra?.map(row)}
        {shown.map(row)}
        {shown.length === 0 && <li className="px-3 py-2 text-small text-ink-muted">No match.</li>}
      </ul>
    </div>
  );
}

function CurrentState({ ann, pending, onOpenQueue }: { ann: ResolveTarget['ann']; pending: Proposal | undefined; onOpenQueue: () => void }) {
  const districts = useCurationDistricts();
  let current: string;
  if (ann.conflict) current = 'Conflict: rows disagree';
  else if (ann.role === 'district') {
    current = ann.match_method === 'manual-excluded'
      ? 'Excluded (manual): not a district'
      : ann.resolved
        ? `${ann.resolved_pcode} ${ann.district_name} [${ann.match_method}]`
        : 'Unresolved';
  } else {
    current = ann.override && ann.resolved && ann.category_id === null ? 'Out of scope (manual)' : ann.resolved ? `${ann.canonical_category} (${ann.category_id})` : 'Unmapped';
  }
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 rounded-md border border-border/10 bg-surface-alt/40 p-3 text-body">
      <dt className="text-small font-bold uppercase text-muted">Raw string</dt>
      <dd className="font-semibold text-ink">&quot;{ann.raw}&quot;</dd>
      <dt className="text-small font-bold uppercase text-muted">Current</dt>
      <dd className="text-ink-2">{current}</dd>
      {ann.candidates && (
        <>
          <dt className="text-small font-bold uppercase text-muted">Candidates</dt>
          <dd>
            <ul className="list-disc pl-4 text-ink-2">
              {ann.candidates.map((c, i) => (
                <li key={i}>
                  {'resolved_pcode' in c
                    ? `${c.resolved_pcode ?? 'unresolved'} ${c.district_name ?? ''} [${c.match_method ?? '?'}]`
                    : `${c.category_id ?? 'unmapped'} ${c.canonical_category ?? ''}`}{' '}
                  ({c.n_rows} rows)
                </li>
              ))}
            </ul>
          </dd>
        </>
      )}
      <dt className="text-small font-bold uppercase text-muted">Affected rows</dt>
      <dd className="text-ink-2" data-testid="affected-rows">{ann.n_rows}</dd>
      {ann.override && (
        <>
          <dt className="text-small font-bold uppercase text-muted">Override</dt>
          <dd className="text-ink-2">
            approved by {ann.override.approved_by}, {formatWhen(ann.override.approved_at)} ({ann.override.proposal_id})
          </dd>
        </>
      )}
      {pending && (
        <>
          <dt className="text-small font-bold uppercase text-muted">Pending</dt>
          <dd className="text-ink-2">
            {pending.proposal_id} by {pending.proposed_by}: → {describeResolution(pending.resolution, districts.data)}
            <button type="button" onClick={onOpenQueue} className="ml-2 text-accent-ink underline">
              Open review queue
            </button>
          </dd>
        </>
      )}
    </dl>
  );
}

export default function ResolveCellModal({
  target,
  onClose,
  onOpenQueue,
}: {
  target: ResolveTarget | null;
  onClose: () => void;
  onOpenQueue: () => void;
}) {
  // The inner form is keyed on the target so all state resets per cell.
  return (
    <Modal open={Boolean(target)} onClose={onClose} title={target ? (target.ann.role === 'district' ? 'Resolve district' : 'Resolve category') : ''}>
      {target && <Body key={`${target.sourceFile}:${target.tableIdx}:${target.ann.row},${target.ann.col}`} target={target} onClose={onClose} onOpenQueue={onOpenQueue} />}
    </Modal>
  );
}

function Body({ target, onClose, onOpenQueue }: { target: ResolveTarget; onClose: () => void; onOpenQueue: () => void }) {
  const { ann } = target;
  const reviewer = useReviewer();
  const invalidate = useInvalidateCuration();
  const isDistrict = ann.role === 'district';
  const districtsQ = useCurationDistricts(isDistrict);
  const categoriesQ = useCurationCategories(!isDistrict);
  const pendingQ = useProposals('pending');
  const pending = ann.pending_proposal_id ? pendingQ.data?.find((p) => p.proposal_id === ann.pending_proposal_id) : undefined;

  const needsPropose = ann.conflict || !ann.resolved;
  const [formOpen, setFormOpen] = useState(needsPropose);
  const [choice, setChoice] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [allProvinces, setAllProvinces] = useState(false);
  const [ack, setAck] = useState(false);
  const [comment, setComment] = useState('');

  // Contract v1.1: the server supplies the key verbatim. When rows disagree it
  // sends key=null plus keys[] and the reviewer must pick one.
  const keyOptions = ann.role === 'district' ? (ann.keys ?? []) : [];
  const [pickedKey, setPickedKey] = useState<number | null>(null);
  const key: DistrictKey | CategoryKey | null = ann.key ?? (pickedKey !== null ? (keyOptions[pickedKey] ?? null) : null);
  const keyForPost = key && 'raw_string' in key ? { raw_string: key.raw_string, source: key.source, province_context: key.province_context } : key;
  const provinceCtx = key && 'province_context' in key ? key.province_context : null;

  const choices: Choice[] = useMemo(() => {
    if (isDistrict) {
      return (districtsQ.data ?? [])
        .filter((d) => allProvinces || !provinceCtx || d.province_name === provinceCtx)
        .map((d) => ({ id: d.pcode, label: `${d.pcode} ${d.name}`, hint: d.province_name, resolution: { pcode: d.pcode } as ProposalResolution, pcode: d.pcode, province: d.province_name }));
    }
    return (categoriesQ.data ?? []).map((c) => ({
      id: c.canonical_category, label: c.canonical_category, hint: c.category_id,
      resolution: { canonical_category: c.canonical_category } as ProposalResolution,
    }));
  }, [isDistrict, districtsQ.data, categoriesQ.data, allProvinces, provinceCtx]);

  const extra: Choice[] = isDistrict
    ? [{ id: '__exclude', label: 'Not a district (exclude)', hint: 'e.g. "Outside Punjab"', resolution: { exclude: true } }]
    : [{ id: '__oos', label: 'Out of scope', hint: 'not a tracked category', resolution: { out_of_scope: true } }];

  // The selected district may be filtered out of view; look it up in the full list.
  const selectedDistrict = isDistrict && choice && !choice.startsWith('__') ? districtsQ.data?.find((d) => d.pcode === choice) : undefined;
  const mismatch = Boolean(selectedDistrict && provinceCtx && selectedDistrict.province_name !== provinceCtx);
  const resolution: ProposalResolution | null = choice
    ? (extra.find((e) => e.id === choice)?.resolution ?? choices.find((c) => c.id === choice)?.resolution ?? (selectedDistrict ? { pcode: selectedDistrict.pcode } : null))
    : null;

  const mut = useMutation({
    mutationFn: (body: ProposalCreate) => api.propose(body),
    onSuccess: async () => {
      await invalidate();
      onClose();
    },
  });

  const canSubmit = Boolean(reviewer && keyForPost && resolution && comment.trim() && (!mismatch || ack));
  const submit = () => {
    if (!resolution || !canSubmit || !keyForPost) return;
    mut.mutate({
      kind: isDistrict ? 'district' : 'category',
      key: keyForPost,
      resolution,
      evidence: { source_file: target.sourceFile, table_idx: target.tableIdx, cell_row: ann.row, cell_col: ann.col },
      comment: comment.trim(),
      ...(mismatch ? { province_mismatch_ack: true } : {}),
    });
  };

  return (
    <div className="flex flex-col gap-3">
      <CurrentState ann={ann} pending={pending} onOpenQueue={onOpenQueue} />
      {key && !(keyOptions.length > 0 && !ann.key) ? (
        <p className="text-small text-ink-muted">
          Key: <code className="rounded bg-surface-sunk px-1">{keyText(key)}</code>
          {isDistrict ? ' (an override applies to this exact key, never to the raw string alone)' : ' (applies to every source)'}
        </p>
      ) : keyOptions.length > 0 ? (
        <fieldset className="flex flex-col gap-1 rounded-md border border-border/10 p-3" data-testid="key-picker">
          <legend className="px-1 text-small font-bold uppercase tracking-[0.08em] text-muted">
            Rows of this cell use different keys. Pick the one to resolve.
          </legend>
          {keyOptions.map((k, i) => (
            <label key={i} className="flex items-center gap-2 text-body text-ink-2">
              <input type="radio" name="key-pick" checked={pickedKey === i} onChange={() => { setPickedKey(i); setChoice(null); setAck(false); }} />
              <span>
                province context: <b>{k.province_context ?? 'none'}</b> · source {k.source ?? 'any'} · {k.n_rows} row{k.n_rows === 1 ? '' : 's'}
              </span>
            </label>
          ))}
        </fieldset>
      ) : (
        <p role="alert" className="rounded-md border border-risk-med/40 bg-risk-med-wash px-3 py-2 text-body text-risk-med">
          The server did not supply a key for this cell, so it cannot be proposed on.
        </p>
      )}

      {ann.pending_proposal_id ? (
        <p className="rounded-md border border-accent-ink/30 bg-accent-wash px-3 py-2 text-body text-accent-ink">
          This key already has a pending proposal. Approve, reject or withdraw it in the review queue before proposing another.
        </p>
      ) : !formOpen ? (
        <div>
          <Button size="sm" variant="ghost" onClick={() => setFormOpen(true)}>
            Propose change
          </Button>
        </div>
      ) : (
        <div className="flex flex-col gap-3 border-t border-border/10 pt-3">
          {!reviewer && (
            <p role="alert" className="rounded-md border border-risk-med/40 bg-risk-med-wash px-3 py-2 text-body text-risk-med">
              Set your reviewer name (top of the Inspector) before proposing.
            </p>
          )}
          {isDistrict && (
            <>
              {provinceCtx && (
                <label className="flex w-fit items-center gap-2 text-small text-ink-muted">
                  <input type="checkbox" checked={allProvinces} onChange={(e) => setAllProvinces(e.target.checked)} className="h-4 w-4" />
                  Show all provinces (default: only {provinceCtx})
                </label>
              )}
              {districtsQ.isError && <p className="text-body text-risk-high">Could not load the district list.</p>}
            </>
          )}
          {!isDistrict && categoriesQ.isError && <p className="text-body text-risk-high">Could not load the category list.</p>}
          <OptionPicker
            label={isDistrict ? 'District' : 'Canonical category'}
            options={choices}
            extra={extra}
            value={choice}
            onChange={(id) => {
              setChoice(id);
              setAck(false);
            }}
            search={search}
            onSearch={setSearch}
          />
          {mismatch && selectedDistrict && (
            <label className="flex items-start gap-2 rounded-md border border-risk-med/40 bg-risk-med-wash px-3 py-2 text-body text-risk-med">
              <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} className="mt-1 h-4 w-4" />
              <span>
                <b>{selectedDistrict.name}</b> is in {selectedDistrict.province_name}, but this table&apos;s province is {provinceCtx}. I confirm this
                cross-province match is intended.
              </span>
            </label>
          )}
          <label className="flex flex-col gap-1">
            <span className="text-small font-bold uppercase tracking-[0.08em] text-muted">Comment (required)</span>
            <textarea
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              rows={3}
              placeholder="Why is this the right resolution? A second reviewer will read this."
              className="w-full rounded border border-border/20 bg-surface px-3 py-2 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
            />
          </label>
          <div className="sticky -bottom-4 -mx-5 -mb-4 flex flex-col gap-2 border-t border-border/10 bg-surface-sunk px-5 py-3">
          {mut.isError && (
            <p role="alert" data-testid="propose-error" className="rounded-md border border-risk-high/40 bg-risk-high-wash px-3 py-2 text-body text-risk-high">
              {errorText(mut.error)}
            </p>
          )}
            <div className="flex items-center justify-end gap-2">
            {resolution && !comment.trim() && <Pill tone="neutral">comment needed</Pill>}
            <Button variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button variant="primary" onClick={submit} disabled={!canSubmit} loading={mut.isPending}>
              Submit proposal
            </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
