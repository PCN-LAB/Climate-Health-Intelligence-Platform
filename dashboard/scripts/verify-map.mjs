// One-off headless verification script (not part of the app build) run by
// the backend-integration worker to confirm the Map screen renders real
// API data end-to-end. Uses playwright-core driving the system's
// google-chrome (no bundled browser download needed).
import { chromium } from 'playwright-core';

const BASE = process.env.CHIP_BASE_URL || 'http://localhost:5173';
const API = process.env.CHIP_API_BASE || 'http://localhost:8000/api';

// Find a category + week with a strong real signal so the screenshot is
// unambiguous (not just an all-NR/rank-censored week).
async function pickTarget() {
  const meta = await fetch(`${API}/meta`).then((r) => r.json());
  const dengue = meta.categories.find((c) => c.label.toLowerCase() === 'dengue');
  const weeks = meta.weeks;
  let best = { week: weeks[weeks.length - 1], total: -1 };
  // Sample a handful of weeks around known 2025 autumn peak plus a broader
  // sweep to be safe, rather than hitting all 446 weeks.
  const candidates = weeks.filter((w) => w >= '2024-W01');
  for (const w of candidates) {
    const r = await fetch(`${API}/map?category=${dengue.id}&epiweek=${w}`).then((x) => x.json());
    const total = r.features.reduce((s, f) => s + (f.value_status === 'reported' ? f.value : 0), 0);
    if (total > best.total) best = { week: w, total };
  }
  return { categoryId: dengue.id, categoryLabel: dengue.label, week: best.week, total: best.total, weekIndex: weeks.indexOf(best.week), weeksCount: weeks.length };
}

const target = await pickTarget();
console.log('TARGET:', target);

const browser = await chromium.launch({
  executablePath: '/usr/bin/google-chrome',
  headless: true,
  args: [
    '--use-gl=angle',
    '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader',
    '--enable-webgl',
    '--ignore-gpu-blocklist',
    '--disable-gpu-sandbox',
    '--no-sandbox',
  ],
});
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const consoleMsgs = [];
page.on('console', (msg) => consoleMsgs.push(`[${msg.type()}] ${msg.text()}`));
page.on('pageerror', (err) => consoleMsgs.push(`[pageerror] ${err.message}`));

await page.goto(`${BASE}/map`, { waitUntil: 'load', timeout: 30000 });
await page.waitForSelector('.chip-map-canvas canvas', { timeout: 20000 });
await page.waitForTimeout(1500);

// --- select the Dengue category via the Carbon Dropdown -------------------
await page.click('#category-dropdown');
await page.waitForTimeout(300);
await page.getByRole('option', { name: target.categoryLabel, exact: true }).click();
await page.waitForTimeout(600);

// --- set the week slider to our target week index by dragging on the
// Carbon Slider's track (it's a custom div[role=slider], not a native
// <input type=range> that accepts a scripted `.value` set — click-to-jump
// on the track is the reliable automation path).
const track = page.locator('.cds--slider__track');
const trackBox = await track.boundingBox();
const frac = target.weekIndex / (target.weeksCount - 1);
const clickX = trackBox.x + trackBox.width * frac;
const clickY = trackBox.y + trackBox.height / 2;
await page.mouse.move(clickX, clickY);
await page.mouse.down();
await page.mouse.move(clickX + 1, clickY);
await page.mouse.up();
await page.waitForTimeout(1200);
const actualIndex = await page.locator('#epiweek-slider').getAttribute('aria-valuenow');
console.log('slider index after drag:', actualIndex, '(target was', target.weekIndex, ')');

const sliderLabel = await page.locator('.chip-map-slider').first().textContent();
console.log('slider label after set:', sliderLabel);

await page.screenshot({ path: '/tmp/chip-map-dengue.png' });

// --- hover to find a real tooltip; scan the whole map and keep the best
// (a 'reported' status with a nonzero value beats a 'zero' or bare status)
let best = null; // { score, text, x, y }
const canvasBox = await page.locator('.chip-map-canvas canvas').boundingBox();
const points = [];
for (let fx = 0.05; fx <= 0.98; fx += 0.03) {
  for (let fy = 0.03; fy <= 0.99; fy += 0.03) {
    points.push([canvasBox.x + canvasBox.width * fx, canvasBox.y + canvasBox.height * fy]);
  }
}
for (const [x, y] of points) {
  await page.mouse.move(x, y);
  await page.waitForTimeout(35);
  const tt = page.locator('.chip-tooltip');
  if (await tt.count()) {
    const text = (await tt.first().textContent())?.trim();
    if (!text || text.includes('No data')) continue;
    // Tooltip textContent concatenates without spaces, e.g.
    // "HyderabadProvinceSindhDengue315Statusreported" — the trailing word
    // after "Status" is the value_status.
    const score = text.endsWith('Statusreported') ? 3 : text.endsWith('zero') ? 2 : /\d/.test(text) ? 1 : 0;
    if (!best || score > best.score) {
      best = { score, text, x, y };
    }
    if (score >= 3) break;
  }
}
if (best) {
  console.log(`BEST tooltip found at screen (${best.x.toFixed(0)},${best.y.toFixed(0)}) [score ${best.score}]:`, best.text);
  await page.mouse.move(best.x, best.y);
  await page.waitForTimeout(150);
  await page.screenshot({ path: '/tmp/chip-map-tooltip.png' });
} else {
  console.log('No tooltip found in scan.');
}

// --- table toggle -----------------------------------------------------
try {
  await page.locator('#table-toggle').click({ timeout: 5000, force: true });
  await page.waitForTimeout(800);
  await page.screenshot({ path: '/tmp/chip-map-table.png' });
  const rowCount = await page.locator('table tbody tr').count();
  console.log('table rows visible:', rowCount);
  if (rowCount > 0) {
    const rows = await page.locator('table tbody tr').allTextContents();
    console.log('first 8 table rows:', rows.slice(0, 8));
  }
} catch (e) {
  console.log('table toggle failed:', e.message);
}

console.log('--- notable console messages ---');
for (const m of consoleMsgs) {
  if (/unmatched|error|warn/i.test(m)) console.log(m);
}

await browser.close();
console.log('DONE');
