// Quick visual check: load the dashboard, settle, screenshot the stage.
import { chromium } from "playwright";
import { resolve } from "node:path";

const profile = process.argv[2] ?? "cinematic";
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
await page.goto("http://127.0.0.1:5173", { waitUntil: "domcontentloaded" });
await page
  .waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, { timeout: 60_000 })
  .catch(() => console.log("(ready-flag timeout)"));
await page.evaluate((p) => window.__ROCKY_SET_PROFILE__?.(p), profile);
await page.waitForTimeout(5000);
const out = resolve("artifacts", `verify-${profile}.png`);
await page.screenshot({ path: out });
console.log(`errors=${errors.length} | ${out}`);
if (errors.length) console.log(errors.slice(0, 5).join("\n"));
await browser.close();