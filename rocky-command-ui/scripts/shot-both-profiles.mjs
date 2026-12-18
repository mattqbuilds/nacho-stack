// Capture dashboard screenshots at the five target resolutions in BOTH
// CINEMATIC and OPERATIONS render profiles, collecting console/page errors so
// runtime GLSL compile failures are caught (they don't fail the build).
// Usage: node scripts/shot-both-profiles.mjs <baseUrl> <prefix>
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const [baseUrl, prefix] = process.argv.slice(2);
if (!baseUrl || !prefix) {
  console.error("usage: node scripts/shot-both-profiles.mjs <baseUrl> <prefix>");
  process.exit(2);
}
const RES = [
  [1920, 1080, "landscape"],
  [2048, 1014, "wide-landscape"],
  [1366, 768, "compact-landscape"],
  [1228, 2048, "portrait-desktop"],
  [1440, 2560, "portrait-large"],
];
const PROFILES = [
  ["cinematic", "cine"],
  ["operations", "ops"],
];

mkdirSync(resolve(ROOT, "artifacts"), { recursive: true });
const browser = await chromium.launch();
try {
  for (const [w, h, label] of RES) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    const errors = [];
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.goto(baseUrl, { waitUntil: "domcontentloaded" });
    await page
      .waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, { timeout: 120_000 })
      .catch(() => console.log(`  (ready-flag timeout at ${w}x${h}; capturing anyway)`));
    await page.waitForTimeout(3000);
    for (const [profile, tag] of PROFILES) {
      await page.evaluate((p) => window.__ROCKY_SET_PROFILE__(p), profile);
      await page.waitForTimeout(2500);
      const out = resolve(ROOT, `artifacts/${prefix}-${tag}-${w}x${h}.png`);
      await page.screenshot({ path: out });
      const scroll = await page.evaluate(() => {
        const de = document.documentElement;
        return {
          docW: de.scrollWidth, docH: de.scrollHeight,
          winW: window.innerWidth, winH: window.innerHeight,
        };
      });
      const overflow = scroll.docH > scroll.winH || scroll.docW > scroll.winW;
      console.log(
        `${prefix}-${tag} ${w}x${h} (${label}) overflow=${overflow ? "YES" : "no"} errors=${errors.length} | ${out}`,
      );
    }
    if (errors.length) console.log(`  console/page errors at ${w}x${h}:\n    ` + errors.slice(0, 8).join("\n    "));
    await page.close();
  }
} finally {
  await browser.close();
}