#!/usr/bin/env node
// Copies the best available Pakistan district boundary file from the shared
// ../geo directory (read-only, owned by another CHIP_full worker) into this
// app's public/geo/ folder so it can be fetched as a static asset.
//
// Preference order:
//   1. geo/pakistan_districts_web.geojson  (P-code-tagged, web-simplified —
//      produced by a concurrent worker; may not exist yet)
//   2. geo/pakistan_districts.geojson      (current fallback, name-keyed)
//
// This script only READS from ../geo and only WRITES under dashboard/. It is
// safe to re-run any time (predev/prebuild do so automatically) and will
// pick up the web-optimized file the moment it appears.

import { existsSync, mkdirSync, copyFileSync, writeFileSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const here = path.dirname(fileURLToPath(import.meta.url));
const dashboardRoot = path.resolve(here, '..');
const geoRoot = path.resolve(dashboardRoot, '..', 'geo');
const outDir = path.join(dashboardRoot, 'public', 'geo');
const outFile = path.join(outDir, 'pakistan_districts.geojson');

const preferred = path.join(geoRoot, 'pakistan_districts_web.geojson');
const fallback = path.join(geoRoot, 'pakistan_districts.geojson');

function main() {
  mkdirSync(outDir, { recursive: true });

  let source = null;
  let joinProperty = 'shapeName';

  if (existsSync(preferred)) {
    source = preferred;
    // The concurrent worker's brief says this file is "P-code-tagged" — try
    // to detect the actual property name rather than hardcoding it, so this
    // script keeps working if they name it differently.
    try {
      const sample = JSON.parse(readFileSync(preferred, 'utf8'));
      const props = sample?.features?.[0]?.properties ?? {};
      const candidate = Object.keys(props).find((k) => /pcode|p_code|admin2pcode|district_code/i.test(k));
      if (candidate) joinProperty = candidate;
    } catch {
      // fall through with default join property guess
    }
  } else if (existsSync(fallback)) {
    source = fallback;
    joinProperty = 'shapeName';
  } else {
    console.error(
      `[sync-geo] Neither ${preferred} nor ${fallback} exist. The map screen will have no geometry until one does.`,
    );
    process.exit(0); // do not fail the dev/build pipeline over missing geo
  }

  copyFileSync(source, outFile);
  writeFileSync(
    path.join(outDir, 'meta.json'),
    JSON.stringify(
      {
        source: path.basename(source),
        joinProperty,
        syncedAt: new Date().toISOString(),
      },
      null,
      2,
    ),
  );
  console.log(`[sync-geo] Copied ${path.basename(source)} -> public/geo/pakistan_districts.geojson`);
  console.log(`[sync-geo] Detected join property: "${joinProperty}"`);
  if (joinProperty !== 'shapeName') {
    console.log(
      `[sync-geo] NOTE: set VITE_GEOJSON_JOIN_PROPERTY=${joinProperty} in .env.local to use it (default is "shapeName").`,
    );
  }
}

main();
