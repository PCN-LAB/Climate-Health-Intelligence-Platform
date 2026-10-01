// Pure request-handling logic for the CHIP mock API, shared between:
//   - mock/server.mjs        (standalone `node mock/server.mjs`)
//   - vite.config.ts          (mounted as dev-server middleware)
//
// Deliberately framework-free: works against the plain Node
// (req, res) contract so it can be used as connect/vite middleware or
// wrapped by node:http directly.

import { nlpDocumentsResponse, nlpDocumentResponse } from './nlpFixture.mjs';
import { applyCuration, handleCuration } from './curation.mjs';
import { buildMockDataset, weekStartDate } from './data.mjs';

let dataset = null;
function getDataset() {
  if (!dataset) dataset = buildMockDataset({ weekCount: 30 });
  return dataset;
}

function sendJson(res, status, body) {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(payload),
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Headers': '*',
    'Cache-Control': 'no-store',
  });
  res.end(payload);
}

function problem(res, status, title, detail) {
  sendJson(res, status, { title, status, detail });
}

function handleMeta(_query, res) {
  const ds = getDataset();
  sendJson(res, 200, {
    categories: ds.categories,
    weeks: ds.weeks,
    provinces: ds.provinces,
    boundary_vintage: ds.boundaryVintage,
  });
}

function handleMap(query, res) {
  const ds = getDataset();
  const category = query.get('category');
  const epiweek = query.get('epiweek');
  if (!category || !ds.cube[category]) {
    return problem(res, 400, 'Unknown category', `category=${category}`);
  }
  if (!epiweek || !ds.weeks.includes(epiweek)) {
    return problem(res, 400, 'Unknown epiweek', `epiweek=${epiweek}`);
  }
  const features = ds.districts.map((d) => {
    const cell = ds.cube[category][d.pcode][epiweek];
    return {
      pcode: d.pcode,
      district: d.district,
      province: d.province,
      value: cell.value,
      value_status: cell.value_status,
    };
  });
  sendJson(res, 200, { epiweek, category, features });
}

function handleTimeseries(query, res) {
  const ds = getDataset();
  const pcode = query.get('pcode');
  const category = query.get('category');
  if (!pcode || !ds.cube[category]?.[pcode]) {
    return problem(res, 404, 'Unknown pcode/category', `pcode=${pcode} category=${category}`);
  }
  const points = ds.weeks.map((epiweek) => {
    const cell = ds.cube[category][pcode][epiweek];
    const clim = ds.climate[pcode][epiweek];
    return {
      epiweek,
      week_start: weekStartDate(ds.weekMeta, epiweek),
      value: cell.value,
      value_status: cell.value_status,
      precip_sum_mm: clim.precip_sum_mm,
      temp_mean: clim.temp_mean,
    };
  });
  sendJson(res, 200, { pcode, category, points });
}

function handleDistrict(pcode, res) {
  const ds = getDataset();
  const d = ds.districts.find((x) => x.pcode === pcode);
  if (!d) return problem(res, 404, 'Unknown district', `pcode=${pcode}`);

  const latest_epiweek = ds.weeks[ds.weeks.length - 1];
  const categories = ds.categories.map((c) => {
    const cell = ds.cube[c.id][pcode][latest_epiweek];
    return { id: c.id, label: c.label, value: cell.value, value_status: cell.value_status };
  });

  const quality = { reported: 0, zero: 0, not_reported: 0 };
  for (const c of ds.categories) {
    for (const w of ds.weeks) {
      const status = ds.cube[c.id][pcode][w].value_status;
      quality[status] += 1;
    }
  }

  sendJson(res, 200, {
    pcode: d.pcode,
    district: d.district,
    province: d.province,
    latest_epiweek,
    categories,
    quality,
  });
}

/**
 * Supplementary endpoint (not part of the core API-CONTRACT.md, but
 * additive/non-breaking): a pre-aggregated national series so the Overview
 * screen's epi-curve-with-climate-overlay doesn't have to fan out to every
 * district's /api/timeseries. A real backend already aggregates
 * gold.epi_weekly / gold.climate_weekly and can expose this cheaply the
 * same way; the frontend falls back to a same-origin sum if this 404s.
 */
function handleNationalTimeseries(query, res) {
  const ds = getDataset();
  const category = query.get('category');
  if (!category || !ds.cube[category]) return problem(res, 400, 'Unknown category', `category=${category}`);

  const points = ds.weeks.map((epiweek) => {
    let totalCases = 0;
    let districtsReported = 0;
    let precipSum = 0;
    let precipN = 0;
    for (const d of ds.districts) {
      const cell = ds.cube[category][d.pcode][epiweek];
      if (cell.value_status !== 'not_reported') {
        totalCases += cell.value ?? 0;
        districtsReported += 1;
      }
      const clim = ds.climate[d.pcode][epiweek];
      precipSum += clim.precip_sum_mm;
      precipN += 1;
    }
    return {
      epiweek,
      week_start: weekStartDate(ds.weekMeta, epiweek),
      total_cases: totalCases,
      districts_reported: districtsReported,
      precip_mean_mm: precipN ? Math.round((precipSum / precipN) * 10) / 10 : 0,
    };
  });

  sendJson(res, 200, { category, points });
}

function handleTop(query, res) {
  const ds = getDataset();
  const category = query.get('category');
  const epiweek = query.get('epiweek');
  const limit = Math.max(1, Math.min(100, Number(query.get('limit')) || 10));
  if (!category || !ds.cube[category]) return problem(res, 400, 'Unknown category', `category=${category}`);
  if (!epiweek || !ds.weeks.includes(epiweek)) return problem(res, 400, 'Unknown epiweek', `epiweek=${epiweek}`);

  const items = ds.districts
    .map((d) => ({ d, cell: ds.cube[category][d.pcode][epiweek] }))
    .filter(({ cell }) => cell.value_status !== 'not_reported' && cell.value !== null)
    .sort((a, b) => (b.cell.value ?? 0) - (a.cell.value ?? 0))
    .slice(0, limit)
    .map(({ d, cell }) => ({ pcode: d.pcode, district: d.district, value: cell.value }));

  sendJson(res, 200, { items });
}

/** Serve the raw GeoJSON boundaries for convenience in dev (not part of the
 * formal API contract — the frontend normally reads the static file copied
 * by scripts/sync-geo.mjs, this just avoids a second static-file server
 * during standalone `node mock/server.mjs` runs). */
function handleGeo(res) {
  getDataset(); // ensure it's been loaded (validates the file exists)
  problem(res, 501, 'Not implemented here', 'Fetch geometry from /geo/pakistan_districts.geojson (static file) instead.');
}

/**
 * Routes one request. Returns true if handled, false if the path did not
 * match any known /api/* route (caller should 404 or call next()).
 */
export function handleApiRequest(req, res) {
  const url = new URL(req.url, 'http://localhost');
  const { pathname, searchParams } = url;

  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET,POST,OPTIONS',
      'Access-Control-Allow-Headers': '*',
    });
    res.end();
    return true;
  }

  if (!pathname.startsWith('/api/')) return false;

  try {
    if (handleCuration(req, res, pathname, searchParams)) return true;
    if (pathname === '/api/meta') {
      handleMeta(searchParams, res);
      return true;
    }
    if (pathname === '/api/map') {
      handleMap(searchParams, res);
      return true;
    }
    if (pathname === '/api/timeseries') {
      handleTimeseries(searchParams, res);
      return true;
    }
    if (pathname === '/api/top') {
      handleTop(searchParams, res);
      return true;
    }
    if (pathname === '/api/national-timeseries') {
      handleNationalTimeseries(searchParams, res);
      return true;
    }
    const districtMatch = pathname.match(/^\/api\/district\/([^/]+)$/);
    if (districtMatch) {
      handleDistrict(decodeURIComponent(districtMatch[1]), res);
      return true;
    }
    if (pathname === '/api/nlp/documents') {
      sendJson(res, 200, nlpDocumentsResponse(searchParams.get('mode') ?? 'real', searchParams.get('q'), applyCuration));
      return true;
    }
    if (pathname === '/api/nlp/document') {
      const doc = nlpDocumentResponse(
        searchParams.get('mode') ?? 'real',
        searchParams.get('source_file'),
        Number(searchParams.get('table_idx')),
        applyCuration,
      );
      if (doc) sendJson(res, 200, doc);
      else problem(res, 404, 'Not found', 'unknown (source_file, table_idx)');
      return true;
    }
    if (pathname === '/api/geo') {
      handleGeo(res);
      return true;
    }
    problem(res, 404, 'Not found', pathname);
    return true;
  } catch (err) {
    console.error('[mock] handler error', err);
    problem(res, 500, 'Internal mock server error', String(err?.message ?? err));
    return true;
  }
}
