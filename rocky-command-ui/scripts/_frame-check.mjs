import { chromium } from "playwright";
import fs from "node:fs";

// Frame-check: capture the particle-stage CANVAS element (just the viewport,
// not the whole dashboard) across resolutions x render profiles, so we can
// measure the face's on-screen bounds and detect clipping / centering.
//
// Usage: node scripts/_frame-check.mjs
// Env:   ROCKY_CHANNEL=msedge (default), OUTDIR=artifacts

const RESOLUTIONS = [
  { w: 1920, h: 1080, name: "1920x1080" },
  { w: 2048, h: 1014, name: "2048x1014" },
  { w: 1366, h: 768, name: "1366x768" },
  { w: 1228, h: 2048, name: "1228x2048" },
  { w: 1440, h: 2560, name: "1440x2560" },
];
const PROFILES = ["cinematic", "operations"];
const OUTDIR = process.env.OUTDIR || "artifacts";
const channel = process.env.ROCKY_CHANNEL || "msedge";

fs.mkdirSync(OUTDIR, { recursive: true });

const browser = await chromium.launch({ channel });
const page = await browser.newPage({ deviceScaleFactor: 1 });

const report = [];
for (const res of RESOLUTIONS) {
  await page.setViewportSize({ width: res.w, height: res.h });
  for (const profile of PROFILES) {
    const url = `http://127.0.0.1:5173/?face=1&morph=1&idle=0`;
    await page.goto(url, { waitUntil: "domcontentloaded" });
    try {
      await page.waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, {
        timeout: 25000,
      });
    } catch {
      /* fall through */
    }
    // set the render profile (DEV-only hook)
    await page.evaluate((p) => window.__ROCKY_SET_PROFILE__?.(p), profile);
    await page.waitForTimeout(4500); // face form + bloom settle

    const canvas = page.locator("canvas").first();
    const box = await canvas.boundingBox();
    const out = `${OUTDIR}/frame-${res.name}-${profile}.png`;
    try {
      await canvas.screenshot({ path: out });
      report.push({ res: res.name, profile, box, out, ok: true });
    } catch (e) {
      report.push({ res: res.name, profile, box, out, ok: false, err: String(e) });
    }
    console.log(
      `${res.name} ${profile}: canvas box=${box ? `${Math.round(box.width)}x${Math.round(box.height)} @(${Math.round(box.x)},${Math.round(box.y)})` : "null"} -> ${out}`,
    );
  }
}

fs.writeFileSync(`${OUTDIR}/frame-report.json`, JSON.stringify(report, null, 2));
await browser.close();
console.log("done; wrote", `${OUTDIR}/frame-report.json`);