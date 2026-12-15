import { chromium } from "playwright";

// Diagnostic: capture one frame from the live dev server to test whether the
// current palette code renders multicolor. Uses DEV-only debug params.
const url = process.env.URL || "http://127.0.0.1:5173/?face=1&morph=1&idle=0";
const out = process.env.OUT || "artifacts/fresh-diag-1920.png";

const browser = await chromium.launch({
  channel: process.env.ROCKY_CHANNEL || "msedge",
});
const page = await browser.newPage({
  viewport: { width: 1920, height: 1080 },
  deviceScaleFactor: 1,
});
await page.goto(url, { waitUntil: "domcontentloaded" });
try {
  await page.waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, {
    timeout: 25000,
  });
} catch {
  // instrumentation not exposed; fall through to fixed wait
}
await page.waitForTimeout(4500); // let face form + bloom settle
await page.screenshot({ path: out });
await browser.close();
console.log("saved", out);