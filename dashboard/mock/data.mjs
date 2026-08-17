// Synthetic data generator for the CHIP mock server.
//
// Plain ESM, zero npm dependencies (per instructions). Builds a deterministic
// in-memory data cube keyed by category -> pcode -> epiweek so every
// endpoint (map, timeseries, district, top) reads from the same coherent
// dataset instead of re-rolling numbers per request.

import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const here = path.dirname(fileURLToPath(import.meta.url));
const dashboardRoot = path.resolve(here, '..');

function loadGeojson() {
  const candidates = [
    path.join(dashboardRoot, 'public', 'geo', 'pakistan_districts.geojson'),
    path.resolve(dashboardRoot, '..', 'geo', 'pakistan_districts_web.geojson'),
    path.resolve(dashboardRoot, '..', 'geo', 'pakistan_districts.geojson'),
  ];
  for (const file of candidates) {
    if (existsSync(file)) {
      const raw = JSON.parse(readFileSync(file, 'utf8'));
      return { file, raw };
    }
  }
  throw new Error(
    '[mock] No district GeoJSON found. Expected one of: ' + candidates.join(', '),
  );
}

// ---- deterministic PRNG (mulberry32) so mock data is stable across restarts
function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hashString(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

function rngFor(...parts) {
  return mulberry32(hashString(parts.join('|')));
}

// ---- ISO epi-week helpers -------------------------------------------------

function isoWeekInfo(date) {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const dayNum = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  const weekNo = Math.ceil(((d - yearStart) / 86400000 + 1) / 7);
  return { year: d.getUTCFullYear(), week: weekNo };
}

function mondayOf(isoYear, isoWeek) {
  const jan4 = new Date(Date.UTC(isoYear, 0, 4));
  const jan4Day = jan4.getUTCDay() || 7;
  const week1Monday = new Date(jan4);
  week1Monday.setUTCDate(jan4.getUTCDate() - jan4Day + 1);
  const monday = new Date(week1Monday);
  monday.setUTCDate(week1Monday.getUTCDate() + (isoWeek - 1) * 7);
  return monday;
}

function formatEpiWeek(year, week) {
  return `${year}-W${String(week).padStart(2, '0')}`;
}

/** Build N consecutive epi-week strings ending at "today". */
function buildWeekSeries(n) {
  const { year, week } = isoWeekInfo(new Date());
  const weeks = [];
  let y = year;
  let w = week;
  for (let i = 0; i < n; i++) {
    weeks.unshift({ epiweek: formatEpiWeek(y, w), year: y, week: w });
    w -= 1;
    if (w < 1) {
      y -= 1;
      // ISO years can have 52 or 53 weeks; 52 is a safe simplification for
      // synthetic data purposes.
      w = 52;
    }
  }
  return weeks;
}

// ---- category definitions ---------------------------------------------

const CATEGORIES = [
  { id: 'dengue', label: 'Dengue', kind: 'disease', seasonal: 'monsoon', baseline: 3 },
  { id: 'malaria', label: 'Malaria', kind: 'disease', seasonal: 'monsoon', baseline: 6 },
  { id: 'awd', label: 'Acute Watery Diarrhoea (AWD)', kind: 'syndrome', seasonal: 'summer', baseline: 8 },
  { id: 'typhoid', label: 'Typhoid', kind: 'disease', seasonal: 'flat', baseline: 4 },
  { id: 'ili', label: 'Influenza-like Illness (ILI)', kind: 'syndrome', seasonal: 'winter', baseline: 10 },
  { id: 'measles', label: 'Measles', kind: 'disease', seasonal: 'spring', baseline: 2 },
];

const NOT_REPORTED_RATE = 0.08;

function seasonalMultiplier(kind, weekOfYear) {
  // weekOfYear ~ 1..52. Monsoon peak ~ W27-W39 (Jul-Sep in Pakistan).
  const peak = {
    monsoon: 33,
    summer: 28,
    winter: 2,
    spring: 14,
    flat: null,
  }[kind];
  if (peak === null || peak === undefined) return 1;
  // distance on a 52-week circular scale
  let d = Math.abs(weekOfYear - peak);
  d = Math.min(d, 52 - d);
  const spread = kind === 'winter' ? 10 : 8;
  return 1 + 2.6 * Math.exp(-(d * d) / (2 * spread * spread));
}

function climateFor(pcode, weekOfYear) {
  // Monsoon-shaped national precip curve (peak ~W33) with per-district jitter.
  let d = Math.abs(weekOfYear - 33);
  d = Math.min(d, 52 - d);
  const base = 220 * Math.exp(-(d * d) / (2 * 8 * 8));
  const rng = rngFor('climate', pcode, weekOfYear);
  const precip = Math.max(0, base * (0.6 + rng() * 0.8) + rng() * 5);

  let dt = Math.abs(weekOfYear - 25);
  dt = Math.min(dt, 52 - dt);
  const tempBase = 24 + 14 * Math.exp(-(dt * dt) / (2 * 10 * 10));
  const temp = tempBase + (rng() - 0.5) * 3;

  return { precip_sum_mm: Math.round(precip * 10) / 10, temp_mean: Math.round(temp * 10) / 10 };
}

function synthPcode(index) {
  return `PKD${String(index + 1).padStart(3, '0')}`;
}

function synthProvincePcode(name) {
  return `PKP-${hashString(name).toString(36).slice(0, 4).toUpperCase()}`;
}

/** Detect whether this GeoJSON is the P-code-tagged "web" file (pcode,
 * district_en, province_en) or the legacy shapeName-only file, and extract a
 * uniform {pcode, district, province} list either way. When pcode is
 * missing we synthesize a stable one, matching the fallback the frontend's
 * join-key config expects (GEOJSON_JOIN_PROPERTY='shapeName'). */
function extractDistricts(raw) {
  const props0 = raw?.features?.[0]?.properties ?? {};
  const hasPcode = 'pcode' in props0;

  if (hasPcode) {
    const districts = raw.features.map((f) => ({
      pcode: String(f.properties.pcode),
      district: String(f.properties.district_en ?? f.properties.district_ref_name ?? f.properties.pcode),
      province: String(f.properties.province_en ?? 'Unknown'),
    }));
    return { districts, joinProperty: 'pcode' };
  }

  const nameProp = 'shapeName' in props0 ? 'shapeName' : Object.keys(props0)[0] || 'shapeName';
  const districts = raw.features
    .map((f, i) => ({
      pcode: synthPcode(i),
      district: String(f.properties?.[nameProp] ?? `District ${i + 1}`),
      province: String(f.properties?.provinceName ?? 'Unknown'),
    }))
    .sort((a, b) => a.district.localeCompare(b.district))
    .map((d, i) => ({ ...d, pcode: synthPcode(i) }));
  return { districts, joinProperty: 'shapeName' };
}

export function buildMockDataset({ weekCount = 30 } = {}) {
  const { file, raw } = loadGeojson();
  const { districts: allDistricts, joinProperty } = extractDistricts(raw);

  // --- Deliberately exercise the geometry<->data mismatch-reporting path.
  // Real-world coverage is ragged (per ORCHESTRATOR-FINDINGS.md F-B, Gilgit-
  // Baltistan and ICT are the thin spots) — so we drop a couple of GB
  // districts from the *data* (their polygons will render with no data,
  // exactly like a real reporting gap) and add a couple of "ghost" data
  // rows with pcodes that don't exist in the geometry at all (simulating a
  // renamed/merged district code from an upstream source). This is purely a
  // mock-data device to keep the unmatched-district notification honest in
  // dev; a real backend's mismatches will be whatever they are.
  const gbDistricts = allDistricts.filter((d) => d.province.replace(/\s+/g, ' ').trim() === 'Gilgit Baltistan');
  const droppedPcodes = new Set(gbDistricts.slice(0, 2).map((d) => d.pcode));
  const districts = allDistricts.filter((d) => !droppedPcodes.has(d.pcode));

  const ghostDistricts = [
    { pcode: 'PK-GHOST-1', district: 'Waziristan Agency (legacy code)', province: 'Khyber Pakhtunkhwa' },
    { pcode: 'PK-GHOST-2', district: 'FATA Region (merged)', province: 'Khyber Pakhtunkhwa' },
  ];
  const dataDistricts = [...districts, ...ghostDistricts];

  const provinceNames = Array.from(new Set(allDistricts.map((d) => d.province))).sort();
  const provinces = provinceNames.map((name) => ({ pcode: synthProvincePcode(name), name }));

  const weeks = buildWeekSeries(weekCount);

  // cube[categoryId][pcode][epiweek] = { value, value_status }
  const cube = {};
  for (const cat of CATEGORIES) {
    cube[cat.id] = {};
    for (const d of dataDistricts) {
      cube[cat.id][d.pcode] = {};
      const districtScale = 0.4 + rngFor('scale', d.pcode)() * 2.2;
      for (const w of weeks) {
        const rng = rngFor(cat.id, d.pcode, w.epiweek);
        const nrRoll = rng();
        if (nrRoll < NOT_REPORTED_RATE) {
          cube[cat.id][d.pcode][w.epiweek] = { value: null, value_status: 'not_reported' };
          continue;
        }
        const mult = seasonalMultiplier(cat.seasonal, w.week);
        const noise = 0.5 + rng() * 1.3;
        const raw_ = cat.baseline * districtScale * mult * noise;
        // ~12% chance of a true zero report even in-season
        const value = rng() < 0.12 ? 0 : Math.max(0, Math.round(raw_));
        cube[cat.id][d.pcode][w.epiweek] = {
          value,
          value_status: value === 0 ? 'zero' : 'reported',
        };
      }
    }
  }

  // climate cube[pcode][epiweek]
  const climate = {};
  for (const d of dataDistricts) {
    climate[d.pcode] = {};
    for (const w of weeks) {
      climate[d.pcode][w.epiweek] = climateFor(d.pcode, w.week);
    }
  }

  console.log(
    `[mock] Loaded geometry from ${file} (${allDistricts.length} districts, join property "${joinProperty}").`,
  );
  console.log(
    `[mock] Serving data for ${dataDistricts.length} districts (${droppedPcodes.size} geometry-only gaps: ` +
      `${[...droppedPcodes].join(', ')}; ${ghostDistricts.length} data-only ghost rows: ` +
      `${ghostDistricts.map((g) => g.pcode).join(', ')}) — intentional, to exercise the mismatch report.`,
  );
  console.log(
    `[mock] Generated ${weeks.length} epi-weeks x ${CATEGORIES.length} categories x ${dataDistricts.length} districts.`,
  );

  return {
    districts: dataDistricts,
    provinces,
    weeks: weeks.map((w) => w.epiweek),
    weekMeta: weeks,
    categories: CATEGORIES.map(({ id, label, kind }) => ({ id, label, kind })),
    cube,
    climate,
    joinProperty,
    boundaryVintage: `mock-${joinProperty}-${allDistricts.length}geom-${dataDistricts.length}data-${new Date().toISOString().slice(0, 10)}`,
  };
}

export function weekStartDate(weekMeta, epiweek) {
  const w = weekMeta.find((x) => x.epiweek === epiweek);
  if (!w) return null;
  return mondayOf(w.year, w.week).toISOString().slice(0, 10);
}
