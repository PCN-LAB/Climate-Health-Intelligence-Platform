// MOCK of the manual-curation API (docs/CURATION-CONTRACT.md v1), in-memory.
// State resets when the mock process restarts. Not a faithful rebuild: the
// "rebuild" just recomputes fixture stats.

import { DOCS } from './nlpFixture.mjs';

const GAZETTEER = [
  ['PK0603', 'Lahore', 'PK06', 'Punjab'],
  ['PK0605', 'Multan (Punjab)', 'PK06', 'Punjab'],
  ['PK0607', 'Rawalpindi', 'PK06', 'Punjab'],
  ['PK0608', 'Faisalabad', 'PK06', 'Punjab'],
  ['PK0610', 'Gujranwala', 'PK06', 'Punjab'],
  ['PK0611', 'Multan', 'PK06', 'Punjab'],
  ['PK0201', 'Karachi', 'PK02', 'Sindh'],
  ['PK0202', 'Hyderabad', 'PK02', 'Sindh'],
  ['PK0301', 'Peshawar', 'PK03', 'Khyber Pakhtunkhwa'],
  ['PK0401', 'Quetta', 'PK04', 'Balochistan'],
  ['PK0701', 'Islamabad', 'PK07', 'Islamabad Capital Territory'],
].map(([pcode, name, province_pcode, province_name]) => ({ pcode, name, province_pcode, province_name }));

const CATEGORIES = [
  ['dengue_suspected', 'dengue suspected', 'Disease'],
  ['dengue', 'dengue', 'Disease'],
  ['dengue_deaths', 'dengue deaths', 'Disease'],
  ['malaria', 'malaria', 'Disease'],
  ['measles', 'measles', 'Disease'],
  ['cholera', 'cholera', 'Disease'],
].map(([category_id, canonical_category, category_kind]) => ({ category_id, canonical_category, category_kind }));

const normLabel = (s) => String(s).toLowerCase().replace(/\s+/g, ' ').trim();
const keyStr = (kind, key) =>
  kind === 'district'
    ? `d|${key.raw_string}|${key.source ?? ''}|${key.province_context ?? ''}`
    : `c|${normLabel(key.reported_label)}`;
const catLabel = (a) => `${a.prefix ?? ''}${a.raw}`;
const districtKey = (doc, a) => ({ raw_string: a.raw, source: doc.source, province_context: a.province ?? null });
// Mock multi-key cell: rows of PITB "Rawalpindi" disagree on province context.
const MULTI = { 'PITB|Rawalpindi': [{ province_context: 'Punjab', n_rows: 2 }, { province_context: null, n_rows: 1 }] };
/** Contract v1.1: keys the server would put on this annotation. */
function keysFor(detail, a) {
  if (a.role === 'category') return { key: { reported_label: catLabel(a) }, keys: [{ reported_label: catLabel(a) }] };
  const m = MULTI[`${detail.source}|${a.raw}`];
  if (m) {
    const keys = m.map((x) => ({ raw_string: a.raw, source: detail.source, province_context: x.province_context, n_rows: x.n_rows }));
    return { key: null, keys, all: keys };
  }
  const k = districtKey(detail, a);
  return { key: k, keys: null, all: [k] };
}

/** @type {any[]} */
const proposals = [];
let seq = 0;
const nextId = () => `P-${String(++seq).padStart(4, '0')}`;
const now = () => new Date().toISOString();

function baseCell(sourceFile, tableIdx, row, col) {
  const d = DOCS.find((x) => x.summary.source_file === sourceFile && x.summary.table_idx === tableIdx);
  if (!d) return null;
  const a = d.detail.cell_annotations.find((x) => x.row === row && x.col === col && x.role !== 'value');
  return a ? { doc: d.summary, ann: a } : null;
}

function activeBy(kindStatus) {
  const m = new Map();
  for (const p of proposals) if (p.status === kindStatus) m.set(keyStr(p.kind, p.key), p);
  return m; // later proposals of the same key supersede earlier ones
}

/** Apply pending/approved curation on top of a fixture document. */
export function applyCuration(detail) {
  const approved = activeBy('approved');
  const pending = activeBy('pending');
  const ann = detail.cell_annotations;
  for (const a of ann) {
    if (a.role === 'value') continue;
    const kk = keysFor(detail, a);
    a.key = kk.key;
    if (a.role === 'district') a.keys = kk.keys;
    const all = (kk.all ?? [kk.key]).map((x) => keyStr(a.role, x));
    const k = all.find((x) => approved.has(x)) ?? all[0];
    const p = all.map((x) => pending.get(x)).find(Boolean);
    a.pending_proposal_id = p ? p.proposal_id : null;
    const o = approved.get(k);
    if (!o) continue;
    a.override = { proposal_id: o.proposal_id, approved_by: o.decided_by, approved_at: o.decided_at };
    a.conflict = false;
    a.candidates = null;
    a.resolved = true;
    if (a.role === 'district') {
      if (o.resolution.exclude) {
        Object.assign(a, { resolved_pcode: null, district_name: null, match_method: 'manual-excluded' });
      } else {
        const g = GAZETTEER.find((x) => x.pcode === o.resolution.pcode);
        Object.assign(a, { resolved_pcode: g.pcode, district_name: g.name, match_method: 'manual' });
      }
    } else if (o.resolution.out_of_scope) {
      Object.assign(a, { canonical_category: 'Out of scope (manual)', category_id: null });
    } else {
      const c = CATEGORIES.find((x) => x.canonical_category === o.resolution.canonical_category);
      Object.assign(a, { canonical_category: c.canonical_category, category_id: c.category_id });
    }
  }
  const at = (r, c, role) => ann.find((x) => x.row === r && x.col === c && x.role === role);
  const dOk = (a) => a.resolved && a.match_method !== 'manual-excluded';
  const cOk = (a) => a.resolved && !(a.override && a.category_id === null);
  for (const row of detail.rows) {
    const d = at(row.district_cell_row, row.district_cell_col, 'district');
    const c = at(row.category_cell_row, row.category_cell_col, 'category');
    Object.assign(row, {
      resolved_pcode: d.resolved_pcode,
      match_method: d.match_method,
      province: d.province,
      category_id: c.category_id,
      canonical_category: c.canonical_category,
    });
    const v = at(row.src_row, row.src_col, 'value');
    if (v) v.resolved = dOk(d) && cOk(c);
  }
  const dAnn = ann.filter((a) => a.role === 'district');
  const cAnn = ann.filter((a) => a.role === 'category');
  const methods = {};
  for (const a of dAnn) methods[a.match_method ?? 'unmatched'] = (methods[a.match_method ?? 'unmatched'] ?? 0) + 1;
  const strs = (list) => {
    const m = new Map();
    for (const a of list) m.set(a.raw, (m.get(a.raw) ?? 0) + 1);
    return [...m].map(([raw, n_cells]) => ({ raw, n_cells }));
  };
  const rs = detail.resolution_summary;
  rs.district_match_methods = methods;
  rs.category = { mapped: cAnn.filter((a) => a.resolved).length, unmapped: cAnn.filter((a) => !a.resolved).length };
  rs.unresolved_district_strings = strs(dAnn.filter((a) => !a.resolved));
  rs.unmapped_category_strings = strs(cAnn.filter((a) => !a.resolved));
  rs.conflicts = ann.filter((a) => a.conflict).length;
  detail.unmatched_district_rows = detail.rows.filter((r) => !r.resolved_pcode && r.match_method !== 'manual-excluded').length;
  detail.unmapped_category_rows = detail.rows.filter((r) => !r.category_id && r.canonical_category !== 'Out of scope (manual)').length;
  return detail;
}

function stats() {
  let total = 0, unm = 0, unc = 0, manual = 0;
  for (const d of DOCS) {
    const x = applyCuration({ ...d.summary, ...structuredClone(d.detail) });
    total += x.total_rows;
    unm += x.unmatched_district_rows;
    unc += x.unmapped_category_rows;
    manual += x.rows.filter((r) => r.match_method === 'manual' || r.match_method === 'manual-excluded').length;
  }
  return { total_rows: total, unmatched_district_rows: unm, unmapped_category_rows: unc, manual_rows: manual };
}

function mkProposal({ kind, key, resolution, evidence, comment, by, at = now() }) {
  const cell = baseCell(evidence.source_file, evidence.table_idx, evidence.cell_row, evidence.cell_col);
  const a = cell?.ann;
  const previous = !a
    ? null
    : kind === 'district'
      ? { matched_pcode: a.resolved_pcode, match_method: a.match_method }
      : { canonical_category: a.canonical_category };
  return {
    proposal_id: nextId(), kind, key, resolution, evidence, status: 'pending',
    proposed_by: by, proposed_at: at, comment, decided_by: null, decided_at: null, decision_comment: null,
    previous, affected_rows: a?.n_rows ?? 0,
  };
}

// --- seeds: one pending (Asha), one approved override (Imran -> Asha) ---
{
  const evA = { source_file: 'mock_pitb_dengue_2024_w44.md', table_idx: 0, cell_row: 6, cell_col: 0 };
  proposals.push(
    mkProposal({
      kind: 'district', key: { raw_string: 'Multan', source: 'PITB', province_context: 'Punjab' },
      resolution: { pcode: 'PK0611' }, evidence: evA, by: 'Asha', at: '2026-09-30T09:12:00Z',
      comment: 'The two candidates disagree; the bulletin is a Punjab table so this is Multan district PK0611.',
    }),
  );
  const evB = { source_file: 'mock_nih_idsr_2024_w44.md', table_idx: 1, cell_row: 0, cell_col: 3 };
  const p = mkProposal({
    kind: 'district', key: { raw_string: 'Quetta', source: 'NIH', province_context: null },
    resolution: { pcode: 'PK0401' }, evidence: evB, by: 'Imran', at: '2026-09-29T14:00:00Z',
    comment: 'Quetta is a gazetteer district (Balochistan); the crosswalk had no row for this source.',
  });
  p.status = 'approved'; p.decided_by = 'Asha'; p.decided_at = '2026-09-29T16:30:00Z'; p.decision_comment = 'Confirmed against the gazetteer.';
  proposals.push(p);
}

const J = 'application/json; charset=utf-8';
function send(res, status, body) {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    'Content-Type': J, 'Content-Length': Buffer.byteLength(payload),
    'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Cache-Control': 'no-store',
  });
  res.end(payload);
}
const problem = (res, status, title, detail) => send(res, status, { title, status, detail });

function readBody(req) {
  return new Promise((resolve) => {
    let s = '';
    req.on('data', (c) => (s += c));
    req.on('end', () => {
      try { resolve(s ? JSON.parse(s) : {}); } catch { resolve(null); }
    });
  });
}

const same = (a, b) => String(a).trim().toLowerCase() === String(b).trim().toLowerCase();

async function post(req, res, pathname) {
  const reviewer = String(req.headers['x-chip-reviewer'] ?? '').trim();
  if (!reviewer) return problem(res, 400, 'Bad request', 'X-CHIP-Reviewer header is required');
  const body = await readBody(req);
  if (body === null) return problem(res, 400, 'Bad request', 'Body is not valid JSON');

  if (pathname === '/api/curation/proposals') {
    const { kind, key, resolution, evidence, comment, province_mismatch_ack } = body;
    if (!['district', 'category'].includes(kind) || !key || !resolution || !evidence)
      return problem(res, 400, 'Bad request', 'kind, key, resolution and evidence are required');
    if (!String(comment ?? '').trim()) return problem(res, 400, 'Bad request', 'A comment is required');
    if (kind === 'district' && resolution.pcode && !GAZETTEER.some((g) => g.pcode === resolution.pcode))
      return problem(res, 422, 'Unprocessable', `pcode ${resolution.pcode} is not in the gazetteer`);
    if (kind === 'category' && resolution.canonical_category && !CATEGORIES.some((c) => c.canonical_category === resolution.canonical_category))
      return problem(res, 422, 'Unprocessable', `canonical_category "${resolution.canonical_category}" does not exist`);
    const k = keyStr(kind, key);
    const dup = proposals.find((p) => p.status === 'pending' && keyStr(p.kind, p.key) === k);
    if (dup) return problem(res, 409, 'Conflict', `There is already a pending proposal (${dup.proposal_id}) for this key`);
    if (kind === 'district' && resolution.pcode && key.province_context) {
      const g = GAZETTEER.find((x) => x.pcode === resolution.pcode);
      if (g.province_name !== key.province_context && province_mismatch_ack !== true)
        return problem(res, 422, 'Unprocessable', `${g.name} (${g.pcode}) is in ${g.province_name}, but this table's province context is ${key.province_context}. Set province_mismatch_ack to confirm.`);
    }
    const p = mkProposal({ kind, key, resolution, evidence, comment: String(comment).trim(), by: reviewer });
    proposals.push(p);
    return send(res, 201, p);
  }

  const m = pathname.match(/^\/api\/curation\/proposals\/([^/]+)\/(approve|reject|withdraw)$/);
  if (!m) return problem(res, 404, 'Not found', pathname);
  const p = proposals.find((x) => x.proposal_id === decodeURIComponent(m[1]));
  if (!p) return problem(res, 404, 'Not found', `No proposal ${m[1]}`);
  if (p.status !== 'pending') return problem(res, 409, 'Conflict', `Proposal is ${p.status}, not pending`);
  const decide = (status, comment) => {
    p.status = status; p.decided_by = reviewer; p.decided_at = now(); p.decision_comment = comment ?? null;
  };
  if (m[2] === 'withdraw') {
    if (!same(reviewer, p.proposed_by)) return problem(res, 403, 'Forbidden', 'Only the proposer can withdraw a proposal');
    decide('withdrawn', body.comment);
    return send(res, 200, p);
  }
  if (m[2] === 'reject') {
    if (!String(body.comment ?? '').trim()) return problem(res, 400, 'Bad request', 'A comment is required to reject');
    decide('rejected', String(body.comment).trim());
    return send(res, 200, p);
  }
  if (same(reviewer, p.proposed_by)) return problem(res, 403, 'Forbidden', 'The approver must be a different person than the proposer');
  const before = stats();
  decide('approved', body.comment ? String(body.comment).trim() : null);
  const failed = /FAILREBUILD/.test(body.comment ?? '');
  const after = stats();
  return send(res, 200, {
    proposal: p,
    rebuild: failed
      ? { ok: false, seconds: 0.4, error: 'mock: simulated rebuild failure', before, after: before }
      : { ok: true, seconds: 2.7, before, after },
  });
}

export function handleCuration(req, res, pathname, searchParams) {
  if (!pathname.startsWith('/api/curation/')) return false;
  if (req.method === 'POST') {
    post(req, res, pathname).catch((e) => problem(res, 500, 'Mock error', String(e?.message ?? e)));
    return true;
  }
  if (pathname === '/api/curation/districts') return send(res, 200, GAZETTEER), true;
  if (pathname === '/api/curation/categories') return send(res, 200, CATEGORIES), true;
  if (pathname === '/api/curation/proposals') {
    const st = searchParams.get('status') ?? 'pending';
    const list = proposals.filter((p) => st === 'all' || p.status === st).slice().reverse();
    return send(res, 200, list), true;
  }
  return problem(res, 404, 'Not found', pathname), true;
}
