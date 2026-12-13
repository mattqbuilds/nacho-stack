#!/usr/bin/env node
// Render-profile verification — rocky-command-ui.
//
// Exercises the two-profile rendering system end-to-end against the DEV server
// (real GPU via ANGLE/D3D11). Three checks:
//   T1 manual switch    : __ROCKY_SET_PROFILE__ (dev-only hook) drives the badge +
//                         render path CINEMATIC <-> OPERATIONS <-> CINEMATIC.
//   T2 ops preservation : face morph + audio response survive the Operations path
//                         (reduced decorative load, preserved face/morph/audio).
//   T3 measured trigger : CPU-throttled (genuinely slow) frames auto-degrade to
//                         Operations; removing the throttle auto-recovers to
//                         Cinematic. The trigger is the SAME measured-frame-time
//                         signal used in production (not a timer / invented data).
//
// Usage: ROCKY_CHANNEL=msedge ROCKY_GL=d3d11 node scripts/verify-render-profile.mjs
import { chromium } from "playwright";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.join(__dirname, "..", "artifacts");
await fs.mkdir(outDir, { recursive: true });

const baseUrl = process.env.ROCKY_UI_URL || "http://127.0.0.1:5173";
const channel = process.env.ROCKY_CHANNEL || "msedge";
const glBackend = (process.env.ROCKY_GL || "d3d11").toLowerCase();
const throttleRate = Number(process.env.ROCKY_THROTTLE || 20);

const browser = await chromium.launch({
  headless: true,
  channel,
  args: ["--enable-webgl", "--use-gl=angle", `--use-angle=${glBackend}`],
});
const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });

const errors = [];
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
page.on("pageerror", (e) => errors.push(String((e && e.message) || e)));

const badge = async () => (await page.locator('[data-testid="render-profile"]').textContent().catch(() => "")).trim();
const waitBadge = (txt, timeout = 12000) =>
  page
    .waitForFunction(
      (t) => {
        const el = document.querySelector('[data-testid="render-profile"]');
        return el && el.textContent.includes(t);
      },
      txt,
      { timeout }
    )
    .then(() => true)
    .catch(() => false);
const ready = () => page.waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, { timeout: 25000 });
const settle = (n = 30) =>
  page.evaluate(async (k) => { for (let i = 0; i < k; i++) await new Promise(requestAnimationFrame); }, n);
const canvasInfo = () =>
  page.evaluate(() => {
    const c = document.querySelector("canvas");
    const d = window.__ROCKY_RENDER__;
    return {
      backingW: c?.width, backingH: c?.height, cssW: c?.clientWidth, cssH: c?.clientHeight,
      devicePixelRatio: window.devicePixelRatio,
      morph: d?.morph, amplitude: d?.amplitude, frames: d?.frames,
    };
  });

const result = { channel, glBackend, baseUrl, throttleRate, hookPresent: false, tests: {}, errors, pass: false };

try {
  // ---------- T1: manual profile switch (dev hook) ----------
  await page.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded", timeout: 30000 });
  await ready();
  await settle(40);
  result.hookPresent = await page.evaluate(() => typeof window.__ROCKY_SET_PROFILE__ === "function");

  const initialBadge = await badge();
  const cineCanvas = await canvasInfo();
  await page.screenshot({ path: path.join(outDir, "profile-cinematic.png") });

  await page.evaluate(() => window.__ROCKY_SET_PROFILE__("operations"));
  const toOps = await waitBadge("OPERATIONS");
  await settle(40);
  const opsCanvas = await canvasInfo();
  await page.screenshot({ path: path.join(outDir, "profile-operations.png") });

  await page.evaluate(() => window.__ROCKY_SET_PROFILE__("cinematic"));
  const toCine = await waitBadge("CINEMATIC");

  result.tests.manualSwitch = {
    initialBadge,
    switchedToOperations: toOps,
    switchedBackToCinematic: toCine,
    cinematicCanvas: cineCanvas,
    operationsCanvas: opsCanvas,
    note: "deviceScaleFactor=1 in headless, so cinematic dpr[1,2] and operations dpr[1,1] both resolve to 1; the dpr reduction is a high-DPI optimization (DERIVED, not observable here).",
  };

  // ---------- T2: morph + audio preserved under Operations ----------
  await page.goto(`${baseUrl}/?face&amp=0.8`, { waitUntil: "domcontentloaded", timeout: 30000 });
  await ready();
  await page
    .waitForFunction(() => window.__ROCKY_RENDER__ && window.__ROCKY_RENDER__.morph > 0.9, { timeout: 15000 })
    .catch(() => {});
  await settle(30);
  const faceCine = await page.evaluate(() => { const d = window.__ROCKY_RENDER__; return { morph: d?.morph, amplitude: d?.amplitude }; });
  await page.screenshot({ path: path.join(outDir, "profile-face-cinematic.png") });

  await page.evaluate(() => window.__ROCKY_SET_PROFILE__("operations"));
  await waitBadge("OPERATIONS");
  await settle(40);
  // sample max amplitude over ~0.5s (envelope may oscillate)
  const faceOps = await page.evaluate(async () => {
    const d = window.__ROCKY_RENDER__;
    let maxAmp = d?.amplitude ?? 0;
    for (let i = 0; i < 30; i++) { maxAmp = Math.max(maxAmp, window.__ROCKY_RENDER__?.amplitude ?? 0); await new Promise(requestAnimationFrame); }
    return { morph: window.__ROCKY_RENDER__?.morph, maxAmplitude: maxAmp };
  });
  await page.screenshot({ path: path.join(outDir, "profile-face-operations.png") });

  result.tests.opsPreservation = {
    cinematic: faceCine,
    operations: faceOps,
    faceFormedInOps: (faceOps.morph ?? 0) > 0.9,
    audioActiveInOps: (faceOps.maxAmplitude ?? 0) > 0,
  };

  // ---------- T3: measured auto-trigger + recovery (CPU throttling) ----------
  await page.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded", timeout: 30000 });
  await ready();
  await settle(30);
  const cdp = await page.context().newCDPSession(page);

  const fps = async (ms) => {
    const a = await page.evaluate(() => window.__ROCKY_RENDER__?.frames ?? 0);
    await page.waitForTimeout(ms);
    const b = await page.evaluate(() => window.__ROCKY_RENDER__?.frames ?? 0);
    return +(((b - a) / ms) * 1000).toFixed(1);
  };
  const baselineFps = await fps(2000);

  await cdp.send("Emulation.setCPUThrottlingRate", { rate: throttleRate });
  const throttledFps = await fps(2000);

  const transitions = [{ t: 0, badge: await badge() }];
  let last = transitions[0].badge;
  const t0 = Date.now();
  let degraded = false;
  while (Date.now() - t0 < 25000) {
    await page.waitForTimeout(400);
    const b = await badge();
    if (b && b !== last) { transitions.push({ t: Date.now() - t0, badge: b }); last = b; }
    if (b.includes("OPERATIONS")) { degraded = true; break; }
  }

  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 1 });
  const t1 = Date.now();
  let recovered = false;
  while (Date.now() - t1 < 20000) {
    await page.waitForTimeout(400);
    const b = await badge();
    if (b && b !== last) { transitions.push({ t: Date.now() - t0, badge: b }); last = b; }
    if (b.includes("CINEMATIC")) { recovered = true; break; }
  }

  result.tests.autoTrigger = {
    baselineFps,
    throttledFps,
    degradedToOperations: degraded,
    recoveredToCinematic: recovered,
    transitions,
    note: "CPU throttling degrades measured frame time; the production trigger is the same measured-frame-time signal, which also rises under GPU pressure.",
  };

  const t1ok = result.tests.manualSwitch;
  const t2ok = result.tests.opsPreservation;
  const t3ok = result.tests.autoTrigger;
  result.pass =
    result.hookPresent &&
    t1ok.initialBadge.includes("CINEMATIC") && t1ok.switchedToOperations && t1ok.switchedBackToCinematic &&
    t2ok.faceFormedInOps && t2ok.audioActiveInOps &&
    t3ok.degradedToOperations && t3ok.recoveredToCinematic &&
    errors.length === 0;
  result.errors = errors;

  console.log(JSON.stringify(result, null, 2));
} catch (err) {
  result.fatal = String((err && err.stack) || err);
  console.error("FATAL:", (err && err.stack) || err);
  process.exitCode = 1;
} finally {
  await fs.writeFile(path.join(outDir, "verify-render-profile.json"), JSON.stringify(result, null, 2));
  await browser.close();
  process.exit(process.exitCode || (result.pass ? 0 : 2));
}