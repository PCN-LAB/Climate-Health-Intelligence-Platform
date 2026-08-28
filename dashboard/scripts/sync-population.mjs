#!/usr/bin/env node
// Copies district population figures from the shared ../geo directory
// (read-only, owned by another CHIP_full worker) into this app's
// public/geo/population.json so the "Rate / 100k" colour-scale mode can
// compute a real per-capita rate even before the backend serves
// population/rate_per_100k on /api/map (see API-CONTRACT.md coordination
// note — a backend worker is adding those fields concurrently). When the
// backend field is present it always wins; this file is the client-side
// fallback, keyed by the same pcode join key as the GeoJSON/API data.
//
// This script only READS from ../geo and only WRITES under dashboard/. It
// is safe to re-run any time (predev/prebuild do so automatically).

import { existsSync, mkdirSync, writeFileSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const here = path.dirname(fileURLToPath(import.meta.url));
const dashboardRoot = path.resolve(here, '..');
const geoRoot = path.resolve(dashboardRoot, '..', 'geo');
const outDir = path.join(dashboardRoot, 'public', 'geo');
const outFile = path.join(outDir, 'population.json');
const srcFile = path.join(geoRoot, 'district_gazetteer.csv');

/** Minimal CSV parser sufficient for the gazetteer file: no embedded commas
 * inside quoted fields are expected in this dataset's population columns,
 * but we still handle simple double-quoted fields defensively. */
function parseCsv(text) {
  const lines = text.split(/\r?\n/).filter((l) => l.length > 0);
  if (lines.length === 0) return { header: [], rows: [] };
  const splitLine = (line) => {
    const out = [];
    let cur = '';
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (inQuotes) {
        if (ch === '"' && line[i + 1] === '"') {
          cur += '"';
          i++;
        } else if (ch === '"') {
          inQuotes = false;
        } else {
          cur += ch;
        }
      } else if (ch === '"') {
        inQuotes = true;
      } else if (ch === ',') {
        out.push(cur);
        cur = '';
      } else {
        cur += ch;
      }
    }
    out.push(cur);
    return out;
  };
  const header = splitLine(lines[0]);
  const rows = lines.slice(1).map(splitLine);
  return { header, rows };
}

function main() {
  mkdirSync(outDir, { recursive: true });

  if (!existsSync(srcFile)) {
    console.error(`[sync-population] ${srcFile} not found — Rate/100k will fall back to backend-only data (may be all null).`);
    // Write an empty map rather than leaving a stale file from a previous run.
    writeFileSync(outFile, JSON.stringify({}, null, 2));
    process.exit(0);
  }

  const { header, rows } = parseCsv(readFileSync(srcFile, 'utf8'));
  const idx = (name) => header.indexOf(name);
  const iPcode = idx('pcode');
  const iPop = idx('population');
  const iYear = idx('population_census_year');
  const iSource = idx('population_source');

  if (iPcode === -1 || iPop === -1) {
    console.error(`[sync-population] ${srcFile} is missing 'pcode' or 'population' columns — wrote empty map.`);
    writeFileSync(outFile, JSON.stringify({}, null, 2));
    process.exit(0);
  }

  const out = {};
  let withPop = 0;
  let withoutPop = 0;
  for (const r of rows) {
    const pcode = r[iPcode];
    if (!pcode) continue;
    const popRaw = r[iPop];
    const population = popRaw !== undefined && popRaw !== '' ? Number(popRaw) : null;
    const valid = population !== null && Number.isFinite(population) && population > 0;
    out[pcode] = {
      population: valid ? population : null,
      census_year: iYear !== -1 && r[iYear] ? Number(r[iYear]) : null,
      source: iSource !== -1 && r[iSource] ? r[iSource] : null,
    };
    if (valid) withPop++;
    else withoutPop++;
  }

  writeFileSync(outFile, JSON.stringify(out, null, 2));
  console.log(
    `[sync-population] Wrote public/geo/population.json: ${withPop} district(s) with population, ` +
      `${withoutPop} without (rendered as "no population data" in Rate/100k mode, never as 0).`,
  );
}

main();
