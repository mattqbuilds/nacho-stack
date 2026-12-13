// Capture dashboard screenshots at the four target resolutions.
// Usage: node scripts/shot-resolutions.mjs <baseUrl> <prefix> [--face]
// --face also captures a ?face=1 variant (morph pinned) for face-readability checks.
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const [baseUrl, prefix, ...flags] = process.argv.slice(2);
if (!baseUrl || !prefix) {
  console.error("usage: node scripts/shot-resolutions.mjs <baseUrl> <prefix> [--face]");
  process.exit(2);
}
const wantFace = flags.includes("--face");
const RES = [
  [1366, 768],
  [1600, 900],
  [1920, 1080],
  [2048, 1014],
];

mkdirSync(resolve(ROOT, "artifacts"), { recursive: true });
const browser = await chromium.launch();
try {
  for (const [w, h] of RES) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    await page.goto(baseUrl, { waitUntil: "domcontentloaded" });
    await page.waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, { timeout: 20_000 });
    // let the boot morph settle + a few frames of the mock feed
    await page.waitForTimeout(3500);
    const out = resolve(ROOT, `artifacts/${prefix}-${w}x${h}.png`);
    await page.screenshot({ path: out });
    // page-scroll check: does the document overflow its viewport?
    const scroll = await page.evaluate(() => ({
      docH: document.documentElement.scrollHeight,
      docW: document.documentElement.scrollWidth,
      winH: window.innerHeight,
      winW: window.innerWidth,
    }));
    console.log(`${prefix} ${w}x${h} -> ${out} | doc ${scroll.docW}x${scroll.docH} vs win ${scroll.winW}x${scroll.winH} | overflow: ${scroll.docH > scroll.winH || scroll.docW > scroll.winW ? "YES" : "no"}`);
    if (wantFace) {
      const p2 = await browser.newPage({ viewport: { width: w, height: h } });
      await p2.goto(`${baseUrl}/?face=1`, { waitUntil: "domcontentloaded" });
      await p2.waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, { timeout: 20_000 });
      await p2.waitForTimeout(3500);
      const out2 = resolve(ROOT, `artifacts/${prefix}-face-${w}x${h}.png`);
      await p2.screenshot({ path: out2 });
      console.log(`${prefix}-face ${w}x${h} -> ${out2}`);
      await p2.close();
    }
    await page.close();
  }
} finally {
  await browser.close();
}