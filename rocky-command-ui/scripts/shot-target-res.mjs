// Capture dashboard screenshots at the five target resolutions.
// Usage: node scripts/shot-target-res.mjs <baseUrl> <prefix>
// Prefix convention: "before-*" / "after-*" for the portrait redesign report.
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const [baseUrl, prefix] = process.argv.slice(2);
if (!baseUrl || !prefix) {
  console.error("usage: node scripts/shot-target-res.mjs <baseUrl> <prefix>");
  process.exit(2);
}
const RES = [
  [1228, 2048, "portrait-desktop"],
  [1440, 2560, "portrait-large"],
  [1920, 1080, "landscape"],
  [2048, 1014, "wide-landscape"],
  [1366, 768, "compact-landscape"],
];

mkdirSync(resolve(ROOT, "artifacts"), { recursive: true });
const browser = await chromium.launch();
try {
  for (const [w, h, label] of RES) {
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    await page.goto(baseUrl, { waitUntil: "domcontentloaded" });
    // Large viewports under SwiftShader can take a while to reach 30 frames.
    await page
      .waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, { timeout: 120_000 })
      .catch(() => console.log(`  (ready-flag timeout at ${w}x${h}; capturing anyway)`));
    await page.waitForTimeout(4000);
    const out = resolve(ROOT, `artifacts/${prefix}-${w}x${h}.png`);
    await page.screenshot({ path: out });
    const scroll = await page.evaluate(() => {
      const de = document.documentElement;
      const header = document.querySelector("header");
      const canvas = document.querySelector("canvas");
      const cb = canvas?.getBoundingClientRect();
      return {
        docW: de.scrollWidth, docH: de.scrollHeight,
        winW: window.innerWidth, winH: window.innerHeight,
        headerH: header ? Math.round(header.getBoundingClientRect().height) : null,
        canvas: cb ? { w: Math.round(cb.width), h: Math.round(cb.height) } : null,
      };
    });
    const overflow = scroll.docH > scroll.winH || scroll.docW > scroll.winW;
    console.log(
      `${prefix} ${w}x${h} (${label}) -> header=${scroll.headerH}px canvas=${scroll.canvas ? `${scroll.canvas.w}x${scroll.canvas.h}` : "none"} overflow=${overflow ? "YES" : "no"} | ${out}`,
    );
    await page.close();
  }
} finally {
  await browser.close();
}
