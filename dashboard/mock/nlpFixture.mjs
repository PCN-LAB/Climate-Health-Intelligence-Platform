// MOCK FIXTURE -- not real bulletin data. Hand-built to follow the NLP
// annotation contract (v2) and to exercise every visual state of the
// annotated source table: spans, a transposed table, a PITB-style prefixed
// category, an unresolved district, an unmapped category, NR, zero,
// an unparsed value and one conflict.

const DISTRICTS = {
  Lahore: ['PK0603', 'Lahore', 'exact'],
  Rawalpindi: ['PK0607', 'Rawalpindi', 'exact'],
  Multan: ['PK0611', 'Multan', 'alias'],
  Karachi: ['PK0201', 'Karachi', 'fuzzy'],
};
const CATS = {
  Suspected: ['dengue_suspected', 'dengue suspected'],
  Confirmed: ['dengue', 'dengue'],
  Deaths: ['dengue_deaths', 'dengue deaths'],
  Malaria: ['malaria', 'malaria'],
  Measles: ['measles', 'measles'],
};

function parseVal(s) {
  const t = s.trim();
  if (t === 'NR') return { value: null, value_status: 'not_reported' };
  if (t === '0') return { value: 0, value_status: 'zero' };
  if (/^\d+$/.test(t)) return { value: Number(t), value_status: 'reported' };
  return { value: null, value_status: 'unparsed' };
}

function build({ source_file, table_idx, table_no, caption, source, orientation, cells, n_header_rows, spans, districtCells, categoryCells, valueCells, prefix, conflicts, epiweek, tableProvince = null }) {
  const ann = [];
  const distRes = new Map();
  const catRes = new Map();
  for (const [r, c] of districtCells) {
    const raw = cells[r][c];
    const d = DISTRICTS[raw];
    const conflict = conflicts.has(`${r},${c},district`);
    distRes.set(`${r},${c}`, Boolean(d));
    const cands = conflict
      ? [
          { raw, resolved_pcode: 'PK0605', district_name: 'Multan', match_method: 'exact', n_rows: 6 },
          { raw, resolved_pcode: 'PK0901', district_name: 'Multan', match_method: 'fuzzy', n_rows: 2 },
        ]
      : null;
    ann.push({ row: r, col: c, role: 'district', raw, province: tableProvince ?? (d ? 'Punjab' : null), resolved_pcode: conflict ? null : (d?.[0] ?? null), district_name: conflict ? null : (d?.[1] ?? null), match_method: conflict ? null : (d?.[2] ?? null), resolved: !conflict && Boolean(d), conflict, n_rows: conflict ? 8 : orientation === 'transposed' ? 4 : 3, candidates: cands });
  }
  for (const [r, c] of categoryCells) {
    const raw = cells[r][c];
    const k = CATS[raw];
    catRes.set(`${r},${c}`, Boolean(k));
    ann.push({ row: r, col: c, role: 'category', raw, prefix: prefix ?? null, canonical_category: k?.[1] ?? null, category_id: k?.[0] ?? null, resolved: Boolean(k), conflict: false, n_rows: 4, candidates: null });
  }
  for (const [r, c, dKey, cKey] of valueCells) {
    const p = parseVal(cells[r][c]);
    ann.push({ row: r, col: c, role: 'value', ...p, value_type: 'count', epiweek_id: epiweek, resolved: distRes.get(dKey) && catRes.get(cKey), conflict: false, n_rows: 1, candidates: null });
  }

  const dAnn = ann.filter((a) => a.role === 'district');
  const cAnn = ann.filter((a) => a.role === 'category');
  const vAnn = ann.filter((a) => a.role === 'value');
  const methods = {};
  for (const a of dAnn) methods[a.match_method ?? 'unmatched'] = (methods[a.match_method ?? 'unmatched'] ?? 0) + 1;
  const vs = {};
  for (const a of vAnn) vs[a.value_status] = (vs[a.value_status] ?? 0) + 1;
  const strs = (list) => {
    const m = new Map();
    for (const a of list) m.set(a.raw, (m.get(a.raw) ?? 0) + 1);
    return [...m].map(([raw, n_cells]) => ({ raw, n_cells }));
  };

  const rows = vAnn.map((v, i) => {
    const vc = valueCells[i];
    const [dr, dc] = vc[2].split(',').map(Number);
    const [cr, cc] = vc[3].split(',').map(Number);
    const d = dAnn.find((a) => a.row === dr && a.col === dc);
    const k = cAnn.find((a) => a.row === cr && a.col === cc);
    return { table_idx, district_raw: d.raw, province: d.province, resolved_pcode: d.resolved_pcode, match_method: d.match_method, category_raw: k.raw, canonical_category: k.canonical_category, category_id: k.category_id, value: v.value, value_status: v.value_status, orientation, epiweek_id: epiweek, src_row: v.row, src_col: v.col, district_cell_row: dr, district_cell_col: dc, category_cell_row: cr, category_cell_col: cc, category_prefix: prefix ?? null, value_type: 'count' };
  });

  const unresolvedD = dAnn.filter((a) => !a.resolved).length;
  return {
    summary: {
      source_file, table_idx, table_no, table_caption: caption, source, publication_date: '2024-11-12',
      total_rows: rows.length,
      unmatched_district_rows: rows.filter((r) => !r.resolved_pcode).length,
      unmapped_category_rows: rows.filter((r) => !r.category_id).length,
      min_epiweek: epiweek, max_epiweek: epiweek,
      _unresolvedD: unresolvedD,
    },
    detail: {
      rows,
      grid: { n_rows: cells.length, n_cols: cells[0].length, n_header_rows, orientation, cells, spans },
      cell_annotations: ann,
      resolution_summary: {
        district_match_methods: methods,
        category: { mapped: cAnn.filter((a) => a.resolved).length, unmapped: cAnn.filter((a) => !a.resolved).length },
        value_status: vs,
        unresolved_district_strings: strs(dAnn.filter((a) => !a.resolved)),
        unmapped_category_strings: strs(cAnn.filter((a) => !a.resolved)),
        conflicts: ann.filter((a) => a.conflict).length,
      },
    },
  };
}

// Doc A: PITB-style, district_rows. Row 0 has "Dengue" spanning 4 cols (the
// heading prefix, not part of the category cell text) and "District" spanning 2 rows.
const cellsA = [
  ['Mock PITB weekly dengue report, epiweek 44', '', '', '', ''],
  ['District', 'Dengue', '', '', 'Malaria'],
  ['', 'Suspected', 'Confirmed', 'Deaths', 'Xyz'],
  ['Lahore', '412', '58', '0', '7'],
  ['Rawalpindi', '230', 'NR', '2', '0'],
  ['Faislabad', '96', '12', '0', '3'],
  ['Multan', '121', '9', 'n/a', '1'],
  ['Total', '859', '79', '2', '11'],
];
const distA = [[3, 0], [4, 0], [5, 0], [6, 0]];
const catA = [[2, 1], [2, 2], [2, 3], [2, 4]];
const valA = [];
for (const [r] of distA) for (const [, c] of catA) valA.push([r, c, `${r},0`, `2,${c}`]);
const A = build({
  source_file: 'mock_pitb_dengue_2024_w44.md', table_idx: 0, table_no: 1,
  caption: 'MOCK FIXTURE: PITB dengue weekly (district rows, prefixed categories)', source: 'PITB',
  orientation: 'district_rows', cells: cellsA, n_header_rows: 3, prefix: 'Dengue | ', epiweek: '2024-W44',
  spans: [
    { row: 0, col: 0, rowspan: 1, colspan: 5 },
    { row: 1, col: 0, rowspan: 2, colspan: 1 },
    { row: 1, col: 1, rowspan: 1, colspan: 3 },
  ],
  districtCells: distA, categoryCells: catA, valueCells: valA,
  conflicts: new Set(['6,0,district']), tableProvince: 'Punjab',
});
// Malaria column has no prefix in reality; keep the fixture simple but mark it plain.
for (const a of A.detail.cell_annotations) if (a.role === 'category' && a.col === 4) a.prefix = null;
for (const r of A.detail.rows) if (r.category_cell_col === 4) r.category_prefix = null;

// Doc B: transposed -- districts are columns, categories are rows.
const cellsB = [
  ['Disease', 'Lahore', 'Karachi', 'Quetta', 'Multan'],
  ['Malaria', '14', '0', 'NR', '5'],
  ['Measles', '3', '21', '8', '0'],
  ['Total', '17', '21', '8', '5'],
];
const distB = [[0, 1], [0, 2], [0, 3], [0, 4]];
const catB = [[1, 0], [2, 0]];
const valB = [];
for (const [r] of catB) for (const [, c] of distB) valB.push([r, c, `0,${c}`, `${r},0`]);
const B = build({
  source_file: 'mock_nih_idsr_2024_w44.md', table_idx: 1, table_no: 1,
  caption: 'MOCK FIXTURE: NIH IDSR weekly (transposed)', source: 'NIH',
  orientation: 'transposed', cells: cellsB, n_header_rows: 1, epiweek: '2024-W44', spans: [],
  districtCells: distB, categoryCells: catB, valueCells: valB, conflicts: new Set(),
});

export const DOCS = [A, B];

export function nlpDocumentsResponse(mode, q, transform = (d) => d) {
  if (mode === 'synthetic') {
    return { mode, items: [], total: 0, note: 'No source documents to inspect: synthetic data is generated, not extracted from bulletins.' };
  }
  const needle = (q ?? '').toLowerCase();
  const items = DOCS.map((d) => {
    const { _unresolvedD, ...s } = transform({ ...d.summary, ...structuredClone(d.detail) }, true);
    const { rows, grid, cell_annotations, resolution_summary, ...summaryOnly } = s;
    return summaryOnly;
  }).filter((s) => !needle || `${s.source_file} ${s.table_caption} ${s.source}`.toLowerCase().includes(needle));
  return { mode, items, total: items.length, note: null };
}

export function nlpDocumentResponse(mode, sourceFile, tableIdx, transform = (d) => d) {
  const d = DOCS.find((x) => x.summary.source_file === sourceFile && x.summary.table_idx === tableIdx);
  if (!d) return null;
  const { _unresolvedD, ...s } = d.summary;
  return transform({ ...s, mode, ...structuredClone(d.detail) });
}
