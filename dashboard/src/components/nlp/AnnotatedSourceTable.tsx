import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { CurationDistrict, NlpCellAnnotation, NlpGrid, Proposal } from '../../api/types';
import { cn } from '../ui/cn';
import { describeResolution, formatWhen } from './curationFormat';
import type { ResolveTarget } from './ResolveCellModal';

type Ann = NlpCellAnnotation;

/** Short, glyph-led marker text. Never colour alone. */
const GLYPH = { ok: '✓', bad: '▲', conflict: '⚠', unparsed: '?', pending: '◷', manual: '✎' } as const;

function plural(n: number, one: string, many = `${one}s`) {
  return `${n} ${n === 1 ? one : many}`;
}

type Candidate = NonNullable<Ann['candidates']>[number];

function candidateText(c: Candidate): string {
  const n = `(${plural(c.n_rows, 'row')})`;
  if ('resolved_pcode' in c)
    return `${c.resolved_pcode ?? 'unresolved'} ${c.district_name ?? c.raw}${c.match_method ? ` [${c.match_method}]` : ''} ${n}`;
  if ('category_id' in c)
    return `${c.category_id ?? 'unmapped'} ${c.canonical_category ?? c.raw}${c.prefix ? ` (heading "${c.prefix}")` : ''} ${n}`;
  return `${c.value ?? 'no number'} ${c.value_status ?? ''} ${n}`.replace('  ', ' ');
}

/** The resolution chain shown on hover/focus: raw -> resolved. */
function CurationTooltipLines({ a, ctx }: { a: Extract<Ann, { role: 'district' | 'category' }>; ctx: TipCtx }) {
  const p = a.pending_proposal_id ? ctx.pendingById.get(a.pending_proposal_id) : undefined;
  return (
    <>
      {a.pending_proposal_id && (
        <p className="font-semibold">
          {GLYPH.pending} Pending review:{' '}
          {p
            ? `proposed by ${p.proposed_by}: → ${describeResolution(p.resolution, ctx.districts)}, awaiting second reviewer`
            : `proposal ${a.pending_proposal_id}, awaiting second reviewer`}
        </p>
      )}
      {a.override && (
        <p className="font-semibold">
          {GLYPH.manual} Manual: approved by {a.override.approved_by}, {formatWhen(a.override.approved_at)} ({a.override.proposal_id})
        </p>
      )}
    </>
  );
}

interface TipCtx {
  pendingById: Map<string, Proposal>;
  districts: CurationDistrict[] | undefined;
}

function ChainTooltipBody({ anns, raw, ctx }: { anns: Ann[]; raw: string; ctx: TipCtx }) {
  return (
    <div className="flex flex-col gap-1.5">
      {anns.map((a) => (
        <div key={a.role} className="flex flex-col gap-0.5">
          {a.role !== 'value' && <CurationTooltipLines a={a} ctx={ctx} />}
          {a.conflict && (
            <p className="font-black uppercase tracking-[0.06em] text-risk-high-wash">
              {GLYPH.conflict} Conflict: rows disagree
            </p>
          )}
          {a.conflict && a.candidates && (
            <ul className="list-disc pl-4 text-on-navy-muted">
              {a.candidates.map((c, i) => (
                <li key={i}>{candidateText(c)}</li>
              ))}
            </ul>
          )}
          {a.role === 'district' && (
            <p>
              <span className="text-on-navy-muted">&quot;{a.raw}&quot;</span> →{' '}
              {a.conflict ? (
                <b>no single resolution</b>
              ) : a.match_method === 'manual-excluded' ? (
                <>
                  <b>excluded (not a district)</b> · {plural(a.n_rows, 'row')}
                </>
              ) : a.resolved ? (
                <>
                  <b>
                    {a.resolved_pcode} {a.district_name}
                  </b>{' '}
                  · crosswalk: {a.match_method ?? 'unknown'} · {plural(a.n_rows, 'row')}
                </>
              ) : (
                <b>not resolved</b>
              )}
              {a.province ? <span className="text-on-navy-muted"> · {a.province}</span> : null}
            </p>
          )}
          {a.role === 'category' && (
            <p>
              {a.prefix ? (
                <>
                  <span className="text-on-navy-muted">heading &quot;{a.prefix}&quot;</span> +{' '}
                  <span className="text-on-navy-muted">cell &quot;{a.raw}&quot;</span>
                </>
              ) : (
                <span className="text-on-navy-muted">&quot;{a.raw}&quot;</span>
              )}{' '}
              →{' '}
              {a.conflict ? (
                <b>no single resolution</b>
              ) : a.override && a.resolved && a.category_id === null ? (
                <>
                  <b>out of scope</b> · {plural(a.n_rows, 'row')}
                </>
              ) : a.resolved ? (
                <>
                  <b>{a.canonical_category}</b> ({a.category_id}) · {plural(a.n_rows, 'row')}
                </>
              ) : (
                <b>not resolved</b>
              )}
            </p>
          )}
          {a.role === 'value' && (
            <p>
              <span className="text-on-navy-muted">&quot;{raw}&quot;</span> →{' '}
              <b>
                {a.conflict
                  ? 'no single value'
                  : a.value_status === 'not_reported'
                  ? 'not reported (NR)'
                  : a.value_status === 'unparsed'
                    ? 'unparsed (no number)'
                    : `${a.value} (${a.value_status})`}
              </b>
              {a.epiweek_id ? ` · ${a.epiweek_id}` : ''}
              {a.value_type ? ` · ${a.value_type}` : ''} · {plural(a.n_rows, 'row')}
              {!a.resolved && !a.conflict && (
                <span className="block text-on-navy-muted">
                  Dimmed: this row&apos;s district or category is not resolved.
                </span>
              )}
            </p>
          )}
        </div>
      ))}
    </div>
  );
}

interface TipState {
  ctx: TipCtx;
  anns: Ann[];
  raw: string;
  rect: DOMRect;
}

function FloatingTip({ tip }: { tip: TipState }) {
  const W = 340;
  const cx = Math.min(Math.max(tip.rect.left + tip.rect.width / 2, W / 2 + 8), window.innerWidth - W / 2 - 8);
  const below = tip.rect.top < 120;
  return (
    <div
      role="tooltip"
      style={{
        position: 'fixed',
        left: cx,
        top: below ? tip.rect.bottom + 8 : tip.rect.top - 8,
        width: W,
        transform: below ? 'translateX(-50%)' : 'translate(-50%, -100%)',
      }}
      className="pointer-events-none z-50 rounded-sm bg-surface-navy px-2.5 py-2 text-small font-medium text-on-navy shadow-lg"
    >
      <ChainTooltipBody anns={tip.anns} raw={tip.raw} ctx={tip.ctx} />
      {tip.anns.some((a) => a.role !== 'value') && (
        <p className="mt-1 text-on-navy-muted">Click or press Enter to resolve or propose a change.</p>
      )}
    </div>
  );
}

function LegendSwatch({ className, children, label }: { className: string; children: ReactNode; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-small text-ink-muted">
      <span
        aria-hidden="true"
        className={cn('inline-flex h-5 min-w-[28px] items-center justify-center px-1 text-small font-bold', className)}
      >
        {children}
      </span>
      {label}
    </span>
  );
}

const headerResolved = 'border-l-[3px] border-l-risk-low bg-risk-low-wash/40';
const headerPending = 'border-2 border-dashed border-accent-ink bg-accent-wash text-accent-ink';
const headerManual = 'border-l-[3px] border-l-accent-ink bg-accent-wash/50';
const headerConflict = 'border-l-[3px] border-l-risk-high bg-surface';
const headerUnresolved = 'border-l-[3px] border-l-risk-high bg-risk-high-wash underline decoration-risk-high decoration-wavy underline-offset-4';
const valueClass: Record<string, string> = {
  reported: 'bg-risk-low-wash/50 text-ink font-semibold tabular-nums text-right',
  zero: 'bg-surface-sunk text-muted tabular-nums text-right',
  not_reported: 'bg-accent-wash text-accent-ink italic font-bold text-center border border-dashed border-accent-ink/60',
  unparsed: 'bg-risk-med-wash text-risk-med text-center border border-risk-med/60',
};

export function Legend() {
  return (
    <div
      className="flex flex-col gap-1.5 rounded-md border border-border/10 bg-surface-alt/40 px-3 py-2"
      aria-label="Legend"
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
        <span className="text-small font-black uppercase tracking-[0.08em] text-muted">District / category</span>
        <LegendSwatch className={headerResolved} label="Resolved">
          {GLYPH.ok}
        </LegendSwatch>
        <LegendSwatch className={headerUnresolved} label="Unresolved / unmapped">
          {GLYPH.bad}
        </LegendSwatch>
        <LegendSwatch className={headerPending} label="Pending review (proposed, needs a second reviewer)">
          {GLYPH.pending}
        </LegendSwatch>
        <LegendSwatch className={headerManual} label="Manual (approved override)">
          {GLYPH.manual}
        </LegendSwatch>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5">
        <span className="text-small font-black uppercase tracking-[0.08em] text-muted">Values</span>
        <LegendSwatch className={valueClass.reported} label="Reported">
          12
        </LegendSwatch>
        <LegendSwatch className={valueClass.zero} label="Zero">
          0
        </LegendSwatch>
        <LegendSwatch className={valueClass.not_reported} label="Not reported (NR, not zero)">
          NR
        </LegendSwatch>
        <LegendSwatch className={valueClass.unparsed} label="Unparsed">
          {GLYPH.unparsed}
        </LegendSwatch>
        <LegendSwatch className="opacity-50 bg-risk-low-wash/50 text-ink" label="Dimmed: row not fully resolved">
          7
        </LegendSwatch>
        <LegendSwatch className="ring-2 ring-inset ring-risk-high bg-surface text-risk-high" label="Conflict">
          {GLYPH.conflict}
        </LegendSwatch>
        <span className="text-small text-ink-muted">Plain cells have no annotation. Hover or focus a marked cell; click or press Enter on a district or category cell to resolve it.</span>
      </div>
    </div>
  );
}

export interface AnnotatedDocMeta {
  sourceFile: string;
  tableIdx: number;
}

export default function AnnotatedSourceTable({
  grid,
  annotations,
  doc,
  pendingById,
  districts,
  onResolve,
  focusCell,
}: {
  grid: NlpGrid;
  annotations: NlpCellAnnotation[];
  doc: AnnotatedDocMeta;
  pendingById: Map<string, Proposal>;
  districts: CurationDistrict[] | undefined;
  onResolve: (t: ResolveTarget) => void;
  focusCell: { row: number; col: number; nonce: number } | null;
}) {
  const [tip, setTip] = useState<TipState | null>(null);
  const [highlight, setHighlight] = useState<string | null>(null);
  const tableRef = useRef<HTMLTableElement>(null);

  // Evidence links from the review queue: scroll to, focus and highlight the cell.
  useEffect(() => {
    if (!focusCell) return;
    const k = `${focusCell.row},${focusCell.col}`;
    setHighlight(k);
    const el = tableRef.current?.querySelector<HTMLElement>(`[data-cell="${k}"]`);
    el?.scrollIntoView({ block: 'center', inline: 'center' });
    el?.focus({ preventScroll: true });
    const t = window.setTimeout(() => setHighlight(null), 6000);
    return () => window.clearTimeout(t);
  }, [focusCell]);
  const headRowRefs = useRef<(HTMLTableRowElement | null)[]>([]);
  const [tops, setTops] = useState<number[]>([]);

  const annByCell = useMemo(() => {
    const m = new Map<string, Ann[]>();
    for (const a of annotations) {
      const k = `${a.row},${a.col}`;
      const list = m.get(k);
      if (list) list.push(a);
      else m.set(k, [a]);
    }
    return m;
  }, [annotations]);

  // Spans are origin cells only: origin gets rowSpan/colSpan, every other
  // cell inside the rectangle is "covered" and not rendered.
  const { origin, covered } = useMemo(() => {
    const origin = new Map<string, { rowspan: number; colspan: number }>();
    const covered = new Set<string>();
    for (const s of grid.spans) {
      if (s.rowspan <= 1 && s.colspan <= 1) continue;
      origin.set(`${s.row},${s.col}`, { rowspan: s.rowspan, colspan: s.colspan });
      for (let r = s.row; r < s.row + s.rowspan; r++)
        for (let c = s.col; c < s.col + s.colspan; c++) if (r !== s.row || c !== s.col) covered.add(`${r},${c}`);
    }
    return { origin, covered };
  }, [grid.spans]);

  // Sticky header rows stack: each header row's top = summed heights of the
  // header rows above it, measured from the DOM.
  const measure = useCallback(() => {
    const hs = headRowRefs.current.slice(0, grid.n_header_rows).map((el) => el?.getBoundingClientRect().height ?? 0);
    const t: number[] = [];
    let acc = 0;
    for (const h of hs) {
      t.push(acc);
      acc += h;
    }
    setTops((prev) => (prev.length === t.length && prev.every((v, i) => Math.abs(v - t[i]) < 0.5) ? prev : t));
  }, [grid.n_header_rows]);
  useLayoutEffect(() => {
    measure();
    window.addEventListener('resize', measure);
    return () => window.removeEventListener('resize', measure);
  }, [measure, grid]);

  const prefixes = useMemo(() => {
    const set = new Set<string>();
    for (const a of annotations) if (a.role === 'category' && a.prefix) set.add(a.prefix);
    return [...set];
  }, [annotations]);

  const show = (el: HTMLElement, anns: Ann[], raw: string) =>
    setTip({ anns, raw, rect: el.getBoundingClientRect(), ctx: { pendingById, districts } });
  const hide = () => setTip(null);

  const headRows: ReactNode[] = [];
  const bodyRows: ReactNode[] = [];
  for (let r = 0; r < grid.n_rows; r++) {
    const isHead = r < grid.n_header_rows;
    const tds: ReactNode[] = [];
    for (let c = 0; c < grid.n_cols; c++) {
      const key = `${r},${c}`;
      if (covered.has(key)) continue;
      const raw = grid.cells[r]?.[c] ?? '';
      const sp = origin.get(key);
      const anns = annByCell.get(key);
      const head = anns?.find((a) => a.role !== 'value') as Extract<Ann, { role: 'district' | 'category' }> | undefined;
      const val = anns?.find((a) => a.role === 'value');
      const conflict = (anns?.some((a) => a.conflict) ?? false) && !head?.pending_proposal_id;

      let stateClass = '';
      let content: ReactNode = raw;
      let label: string | undefined;
      if (head) {
        const isPending = Boolean(head.pending_proposal_id);
        const isManual = Boolean(head.override) && !isPending;
        const excluded = (head.role === 'district' && head.match_method === 'manual-excluded') || (head.role === 'category' && Boolean(head.override) && head.resolved && head.category_id === null);
        stateClass = isPending
          ? headerPending
          : isManual
            ? headerManual
            : head.conflict
              ? headerConflict
              : head.resolved
                ? headerResolved
                : headerUnresolved;
        const stateName = isPending
          ? 'pending review'
          : isManual
            ? excluded
              ? 'excluded (manual)'
              : 'manual'
            : head.conflict
              ? 'conflict'
              : head.resolved
                ? 'resolved'
                : 'unresolved';
        content = (
          <span className="inline-flex items-center gap-1.5">
            {!head.conflict && (
              <span
                aria-hidden="true"
                className={cn('text-[10px]', isPending || isManual ? 'text-accent-ink' : head.resolved ? 'text-risk-low' : 'text-risk-high')}
              >
                {isPending ? GLYPH.pending : isManual ? GLYPH.manual : head.resolved ? GLYPH.ok : GLYPH.bad}
              </span>
            )}
            {raw}
            {isPending && <span className="text-small font-black uppercase text-accent-ink">pending review</span>}
            {isManual && <span className="text-small font-black uppercase text-accent-ink">{stateName}</span>}
            {!isPending && !isManual && !head.resolved && !head.conflict && (
              <span className="text-small font-black uppercase text-risk-high">unresolved</span>
            )}
          </span>
        );
        label = `${raw}: ${stateName}`;
      } else if (val && val.role === 'value') {
        stateClass = valueClass[val.value_status ?? ''] ?? valueClass.reported;
        if (val.value_status === 'not_reported') content = 'NR';
        else if (val.value_status === 'unparsed') content = `${GLYPH.unparsed} ${raw}`;
        label = `${raw}: ${val.value_status}${val.resolved || val.conflict ? '' : ', row not fully resolved'}`;
      }
      if (conflict) {
        stateClass += ' ring-2 ring-inset ring-risk-high';
        content = (
          <span className="inline-flex items-center gap-1">
            <span aria-hidden="true" className="rounded-sm bg-risk-high px-1 text-small font-black text-surface">
              {GLYPH.conflict}
            </span>
            {content}
          </span>
        );
        label = `${label ?? raw}, conflict`;
      }

      const firstColSticky = c === 0 && (sp?.colspan ?? 1) === 1;
      const Tag = isHead ? 'th' : 'td';
      const interactive = Boolean(anns);
      const activate = head
        ? () => {
            hide();
            onResolve({
              ann: head,
              sourceFile: doc.sourceFile,
              tableIdx: doc.tableIdx,
            });
          }
        : undefined;
      tds.push(
        <Tag
          key={key}
          rowSpan={sp && sp.rowspan > 1 ? sp.rowspan : undefined}
          colSpan={sp && sp.colspan > 1 ? sp.colspan : undefined}
          scope={isHead ? (sp && sp.colspan > 1 ? 'colgroup' : 'col') : undefined}
          tabIndex={interactive ? 0 : undefined}
          aria-label={interactive ? label : undefined}
          onMouseEnter={interactive ? (e) => show(e.currentTarget, anns!, raw) : undefined}
          onMouseLeave={interactive ? hide : undefined}
          onFocus={interactive ? (e) => show(e.currentTarget, anns!, raw) : undefined}
          onBlur={interactive ? hide : undefined}
          data-cell={key}
          data-state={head ? (head.pending_proposal_id ? 'pending' : head.override ? 'manual' : head.conflict ? 'conflict' : head.resolved ? 'resolved' : 'unresolved') : undefined}
          aria-haspopup={head ? 'dialog' : undefined}
          onClick={activate}
          onKeyDown={
            interactive
              ? (e) => {
                  if (e.key === 'Escape') hide();
                  else if (activate && (e.key === 'Enter' || e.key === ' ')) {
                    e.preventDefault();
                    activate();
                  }
                }
              : undefined
          }
          style={isHead ? { top: tops[r] ?? 0 } : undefined}
          className={cn(
            'border border-border/10 px-2.5 py-1.5 align-middle text-body',
            'focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus',
            isHead ? 'sticky z-20 bg-surface-sunk text-left font-black text-ink-2' : 'bg-surface text-ink-2',
            !isHead && c === 0 && 'font-semibold',
            firstColSticky && (isHead ? 'left-0 z-30' : 'sticky left-0 z-10'),
            stateClass,
            head && 'cursor-pointer',
            highlight === key && 'outline outline-4 -outline-offset-2 outline-accent-ink',
            val && !val.resolved && !val.conflict && 'opacity-55',
          )}
        >
          {content}
        </Tag>,
      );
    }
    (isHead ? headRows : bodyRows).push(
      <tr
        key={r}
        ref={isHead ? (el) => void (headRowRefs.current[r] = el) : undefined}
      >
        {tds}
      </tr>,
    );
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <Legend />
      {prefixes.length > 0 && (
        <p
          className="rounded-md border border-border/10 bg-accent-wash px-3 py-2 text-body text-accent-ink"
          data-testid="section-heading"
        >
          <span className="font-black">Section heading{prefixes.length > 1 ? 's' : ''}:</span>{' '}
          {prefixes.map((p, i) => (
            <span key={p}>
              {i > 0 && ' · '}
              <b>{p.replace(/\s*\|\s*$/, '')}</b>
            </span>
          ))}{' '}
          — prepended to {prefixes.length > 1 ? 'the column categories they apply to' : 'every column category'}
        </p>
      )}
      <div className="max-h-[560px] min-h-0 flex-1 overflow-auto rounded-md border border-border/10" onScroll={hide}>
        <table ref={tableRef} className="min-w-full border-separate border-spacing-0 text-body">
          <caption className="sr-only">
            Source table grid ({grid.n_rows} rows, {grid.n_cols} columns, orientation {grid.orientation ?? 'unknown'})
          </caption>
          <thead>{headRows}</thead>
          <tbody>{bodyRows}</tbody>
        </table>
      </div>
      <p className="text-small text-ink-muted">
        {grid.n_rows} × {grid.n_cols} grid · {grid.n_header_rows} header row{grid.n_header_rows === 1 ? '' : 's'} ·
        orientation {grid.orientation ?? 'unknown'}
      </p>
      {tip && <FloatingTip tip={tip} />}
    </div>
  );
}
