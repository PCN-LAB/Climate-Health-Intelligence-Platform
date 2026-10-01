import { useEffect, useMemo, useState } from 'react';
import { useCurationDistricts, useNlpDocument, useNlpDocuments, useProposals } from '../../api/queries';
import type { NlpDocumentDetail, NlpDocumentSummary, NlpExtractedRow, ProposalEvidence } from '../../api/types';
import { ApiError } from '../../api/client';
import { Card, Pill, Skeleton, type PillTone } from '../ui';
import { cn } from '../ui/cn';
import AnnotatedSourceTable from './AnnotatedSourceTable';
import ResolveCellModal, { type ResolveTarget } from './ResolveCellModal';
import ReviewQueue from './ReviewQueue';
import ReviewerControl from './ReviewerControl';
import ResolutionSummaryPanel from './ResolutionSummaryPanel';
import { formatEpiWeekLabel } from '../../utils/epiweek';

const valueStatusTone: Record<string, PillTone> = {
  reported: 'low',
  zero: 'neutral',
  not_reported: 'info',
  unparsed: 'med',
};

function epiweekRangeLabel(min: string | null, max: string | null): string {
  if (!min && !max) return 'no epiweek data';
  if (min === max) return formatEpiWeekLabel(min!);
  return `${min ? formatEpiWeekLabel(min) : '—'} – ${max ? formatEpiWeekLabel(max) : '—'}`;
}

type InspectorTab = 'annotated' | 'rows' | 'queue';
type FocusCell = { row: number; col: number; nonce: number };

function DocumentView({
  doc,
  tab,
  setTab,
  pendingCount,
  focusCell,
  onResolve,
  onOpenEvidence,
}: {
  doc: NlpDocumentDetail;
  tab: InspectorTab;
  setTab: (t: InspectorTab) => void;
  pendingCount: number;
  focusCell: FocusCell | null;
  onResolve: (t: ResolveTarget) => void;
  onOpenEvidence: (e: ProposalEvidence) => void;
}) {
  const pendingQ = useProposals('pending');
  const districtsQ = useCurationDistricts();
  const pendingById = useMemo(() => new Map((pendingQ.data ?? []).map((p) => [p.proposal_id, p])), [pendingQ.data]);
  const effective = !doc.grid && tab === 'annotated' ? 'rows' : tab;
  const tabs: { id: InspectorTab; label: string }[] = [
    { id: 'annotated', label: 'Annotated table' },
    { id: 'rows', label: 'Extracted rows' },
    { id: 'queue', label: `Review queue (${pendingCount} pending)` },
  ];
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      <div role="tablist" aria-label="Document view" className="flex gap-1 border-b border-border/10">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={effective === t.id}
            disabled={t.id === 'annotated' && !doc.grid}
            onClick={() => setTab(t.id)}
            className={cn(
              '-mb-px border-b-2 px-3 py-1.5 text-body font-semibold disabled:cursor-not-allowed disabled:opacity-50',
              'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
              effective === t.id ? 'border-accent-ink text-accent-ink' : 'border-transparent text-ink-muted hover:text-ink-2',
            )}
          >
            {t.label}
          </button>
        ))}
      </div>
      {!doc.grid && effective !== 'queue' && (
        <p className="rounded-md border border-border/10 bg-surface-sunk px-3 py-2 text-body text-ink-muted">
          No source grid is stored for this table, so the annotated view is unavailable. Showing the extracted rows.
        </p>
      )}
      {effective === 'queue' ? (
        <ReviewQueue onOpenEvidence={onOpenEvidence} />
      ) : effective === 'annotated' && doc.grid ? (
        <>
          <ResolutionSummaryPanel summary={doc.resolution_summary} />
          <AnnotatedSourceTable
            grid={doc.grid}
            annotations={doc.cell_annotations}
            doc={{ sourceFile: doc.source_file, tableIdx: doc.table_idx }}
            pendingById={pendingById}
            districts={districtsQ.data}
            onResolve={onResolve}
            focusCell={focusCell}
          />
        </>
      ) : (
        <ExtractedRowsTable rows={doc.rows} />
      )}
    </div>
  );
}

function DocumentListItem({
  doc,
  selected,
  onSelect,
}: {
  doc: NlpDocumentSummary;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={cn(
        'flex w-full flex-col gap-1.5 rounded-md border px-3 py-2.5 text-left transition-colors',
        'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
        selected
          ? 'border-accent-ink/40 bg-accent-wash'
          : 'border-border/10 bg-surface hover:border-border/25 hover:bg-surface-sunk',
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="line-clamp-2 text-small font-semibold text-ink-2">
          {doc.table_caption?.replace(/\*\*/g, '').replace(/^#+\s*/, '') || `Table ${doc.table_idx}`}
        </p>
        <Pill tone="neutral" className="shrink-0">
          {doc.source ?? 'unknown'}
        </Pill>
      </div>
      <p className="text-small text-ink-muted">
        {doc.source_file} · table {doc.table_no} · {epiweekRangeLabel(doc.min_epiweek, doc.max_epiweek)}
      </p>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="text-small text-muted">{doc.total_rows} rows</span>
        {doc.unmatched_district_rows > 0 && (
          <Pill tone="high" title="Rows whose district string did not match the crosswalk">
            {doc.unmatched_district_rows} unmatched district{doc.unmatched_district_rows === 1 ? '' : 's'}
          </Pill>
        )}
        {doc.unmapped_category_rows > 0 && (
          <Pill tone="med" title="Rows whose category string did not map to a canonical category">
            {doc.unmapped_category_rows} unmapped categor{doc.unmapped_category_rows === 1 ? 'y' : 'ies'}
          </Pill>
        )}
        {doc.unmatched_district_rows === 0 && doc.unmapped_category_rows === 0 && (
          <Pill tone="low">All rows resolved</Pill>
        )}
      </div>
    </button>
  );
}

function ExtractedRowsTable({ rows }: { rows: NlpExtractedRow[] }) {
  const [onlyFlagged, setOnlyFlagged] = useState(false);

  const visible = useMemo(
    () => (onlyFlagged ? rows.filter((r) => !r.resolved_pcode || !r.category_id) : rows),
    [rows, onlyFlagged],
  );

  return (
    <div className="flex h-full min-h-0 flex-col gap-2">
      <label className="flex w-fit items-center gap-2 text-small text-ink-muted">
        <input
          type="checkbox"
          checked={onlyFlagged}
          onChange={(e) => setOnlyFlagged(e.target.checked)}
          className="h-4 w-4 rounded border-border/40"
        />
        Show only unmatched / unmapped rows ({rows.filter((r) => !r.resolved_pcode || !r.category_id).length})
      </label>

      <div className="min-h-0 flex-1 overflow-auto rounded-md border border-border/10">
        <table className="w-full min-w-[880px] border-collapse text-body">
          <thead className="sticky top-0 z-10 bg-surface-sunk">
            <tr className="border-b border-border/10 text-left">
              {['District (raw)', 'Province', 'Category (raw)', 'Value', 'Status', 'Orientation', 'Epiweek'].map(
                (label) => (
                  <th
                    key={label}
                    className="px-3 py-2 text-small font-black uppercase tracking-[0.08em] text-muted"
                  >
                    {label}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {visible.map((r, i) => {
              const districtUnmatched = !r.resolved_pcode;
              const categoryUnmapped = !r.category_id;
              return (
                <tr
                  key={`${r.src_row}:${r.src_col}:${i}`}
                  className={cn(
                    'border-b border-border/10 odd:bg-surface even:bg-surface-alt/40',
                    (districtUnmatched || categoryUnmapped) && 'bg-risk-high-wash/40',
                  )}
                >
                  <td className="px-3 py-2 align-top">
                    <div className="font-semibold text-ink-2">{r.district_raw}</div>
                    {districtUnmatched ? (
                      <Pill tone="high" className="mt-1">
                        Unmatched
                      </Pill>
                    ) : (
                      <span className="text-small text-ink-muted">
                        → {r.resolved_pcode} · {r.match_method}
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2 align-top text-ink-muted">{r.province ?? '—'}</td>
                  <td className="px-3 py-2 align-top">
                    <div className="font-semibold text-ink-2">{r.category_raw}</div>
                    {categoryUnmapped ? (
                      <Pill tone="med" className="mt-1">
                        Unmapped
                      </Pill>
                    ) : (
                      <span className="text-small text-ink-muted">→ {r.canonical_category}</span>
                    )}
                  </td>
                  <td className="px-3 py-2 align-top font-semibold text-ink tabular-nums">
                    {r.value_status === 'not_reported' || r.value_status === 'unparsed'
                      ? '—'
                      : (r.value ?? 0).toLocaleString()}
                  </td>
                  <td className="px-3 py-2 align-top">
                    <Pill tone={valueStatusTone[r.value_status] ?? 'neutral'}>{r.value_status}</Pill>
                  </td>
                  <td className="px-3 py-2 align-top text-ink-muted">{r.orientation ?? '—'}</td>
                  <td className="px-3 py-2 align-top text-ink-muted">{r.epiweek_id ?? '—'}</td>
                </tr>
              );
            })}
            {visible.length === 0 && (
              <tr>
                <td colSpan={7} className="px-3 py-6 text-center text-body text-ink-muted">
                  No rows match this filter.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function NlpInspectorScreen() {
  const [q, setQ] = useState('');
  const [selected, setSelected] = useState<{ sourceFile: string; tableIdx: number } | null>(null);
  const [tab, setTab] = useState<InspectorTab>('annotated');
  const [focusCell, setFocusCell] = useState<FocusCell | null>(null);
  const [resolveTarget, setResolveTarget] = useState<ResolveTarget | null>(null);
  const pendingCount = useProposals('pending').data?.length ?? 0;

  // Evidence link: select that document, show the annotated tab, focus the cell.
  const openEvidence = (e: ProposalEvidence) => {
    setSelected({ sourceFile: e.source_file, tableIdx: e.table_idx });
    setTab('annotated');
    setFocusCell({ row: e.cell_row, col: e.cell_col, nonce: Date.now() });
  };

  const docsQ = useNlpDocuments(q || undefined);
  const detailQ = useNlpDocument(selected?.sourceFile, selected?.tableIdx);

  // Auto-select the first document once the list loads, so the screen
  // isn't a dead panel on first visit -- picks the most recent real
  // extraction (documents are already ordered newest-epiweek-first).
  useEffect(() => {
    if (!selected && docsQ.data?.items.length) {
      const first = docsQ.data.items[0];
      setSelected({ sourceFile: first.source_file, tableIdx: first.table_idx });
    }
  }, [docsQ.data, selected]);

  const isSynthetic = docsQ.data?.mode === 'synthetic';

  return (
    <div className="flex flex-col gap-card-gap p-gutter">
      <div>
        <p className="text-body text-ink-muted">
          Bulletin-extraction inspection tooling for the ingestion pipeline — pick a source bulletin table and see
          exactly what was extracted from it, including which district and category strings the pipeline could not
          resolve.
        </p>
      </div>
      <ReviewerControl />

      {docsQ.isLoading && (
        <div className="grid grid-cols-1 gap-card-gap lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.7fr)]">
          <Skeleton className="h-96 w-full" />
          <Skeleton className="h-96 w-full" />
        </div>
      )}

      {docsQ.isError && (
        <Card tone="surface" className="border-risk-high/30 bg-risk-high-wash p-4 text-risk-high">
          Failed to load documents from the API. Is the backend running?
        </Card>
      )}

      {docsQ.data && isSynthetic && (
        <Card density="comfortable">
          <Card.Body>
            <p className="text-body text-ink-2">
              {docsQ.data.note ??
                'No source documents to inspect — synthetic data is generated, not extracted from bulletins.'}
            </p>
          </Card.Body>
        </Card>
      )}

      {docsQ.data && !isSynthetic && (
        <div className="grid min-h-0 grid-cols-1 gap-card-gap lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.7fr)]">
          <Card density="comfortable" className="flex min-h-0 min-w-0 flex-col">
            <Card.Header>
              <div className="flex w-full flex-col gap-2">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-body font-black uppercase tracking-[0.08em] text-muted">
                    Extracted documents ({docsQ.data.total})
                  </h3>
                </div>
                <label className="flex items-center gap-2">
                  <span className="sr-only">Search documents</span>
                  <input
                    type="search"
                    value={q}
                    onChange={(e) => setQ(e.target.value)}
                    placeholder="Search by filename, caption, or source…"
                    className="h-8 w-full rounded border border-border/20 bg-surface px-3 text-body text-ink-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
                  />
                </label>
              </div>
            </Card.Header>
            <Card.Body className="min-h-0 overflow-auto">
              <div className="flex flex-col gap-2">
                {docsQ.data.items.map((doc) => (
                  <DocumentListItem
                    key={`${doc.source_file}::${doc.table_idx}`}
                    doc={doc}
                    selected={selected?.sourceFile === doc.source_file && selected?.tableIdx === doc.table_idx}
                    onSelect={() => setSelected({ sourceFile: doc.source_file, tableIdx: doc.table_idx })}
                  />
                ))}
                {docsQ.data.items.length === 0 && (
                  <p className="text-body text-ink-muted">No documents match &quot;{q}&quot;.</p>
                )}
              </div>
            </Card.Body>
          </Card>

          <Card density="comfortable" className="flex min-h-0 min-w-0 flex-col">
            {!selected && (
              <Card.Body>
                <p className="text-body text-ink-muted">Select a document on the left to inspect its extracted rows.</p>
              </Card.Body>
            )}

            {selected && detailQ.isLoading && (
              <Card.Body>
                <Skeleton className="h-80 w-full" />
              </Card.Body>
            )}

            {selected && detailQ.isError && (
              <Card.Body>
                <p className="text-body text-risk-high">
                  {detailQ.error instanceof ApiError
                    ? `${detailQ.error.status}: ${detailQ.error.message}${detailQ.error.detail ? ` — ${detailQ.error.detail}` : ''}`
                    : 'Failed to load this document.'}
                </p>
              </Card.Body>
            )}

            {selected && detailQ.data && (
              <>
                <Card.Header>
                  <div className="flex w-full flex-col gap-1">
                    <h3 className="text-body font-semibold text-ink-2">
                      {detailQ.data.table_caption?.replace(/\*\*/g, '').replace(/^#+\s*/, '') ||
                        `Table ${detailQ.data.table_no}`}
                    </h3>
                    <p className="text-small text-ink-muted">
                      {detailQ.data.source_file} · table {detailQ.data.table_no} · source{' '}
                      {detailQ.data.source ?? 'unknown'} · {epiweekRangeLabel(detailQ.data.min_epiweek, detailQ.data.max_epiweek)}
                      {detailQ.data.publication_date ? ` · published ${detailQ.data.publication_date}` : ''}
                    </p>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-small text-muted">{detailQ.data.total_rows} rows extracted</span>
                      {detailQ.data.unmatched_district_rows > 0 && (
                        <Pill tone="high">{detailQ.data.unmatched_district_rows} unmatched district rows</Pill>
                      )}
                      {detailQ.data.unmapped_category_rows > 0 && (
                        <Pill tone="med">{detailQ.data.unmapped_category_rows} unmapped category rows</Pill>
                      )}
                    </div>
                  </div>
                </Card.Header>
                <Card.Body className="min-h-0 flex-1">
                  <DocumentView
                    key={`${detailQ.data.source_file}::${detailQ.data.table_idx}`}
                    doc={detailQ.data}
                    tab={tab}
                    setTab={setTab}
                    pendingCount={pendingCount}
                    focusCell={focusCell}
                    onResolve={setResolveTarget}
                    onOpenEvidence={openEvidence}
                  />
                </Card.Body>
              </>
            )}
          </Card>
        </div>
      )}
      <ResolveCellModal
        target={resolveTarget}
        onClose={() => setResolveTarget(null)}
        onOpenQueue={() => {
          setResolveTarget(null);
          setTab('queue');
        }}
      />
    </div>
  );
}
