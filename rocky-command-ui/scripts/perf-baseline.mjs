#!/usr/bin/env node
// ============================================================================
// ROCKY PARTICLE ENGINE — Phase A performance baseline harness.
// Measures REAL FPS / frame-time percentiles, per-GPU util+VRAM (nvidia-smi),
// WebGL renderer identity, JS-heap memory + long-task (GC) samples.
// Reuses the Phase-7 real-GPU browser recipe (msedge + ANGLE/D3D11).
//
// Usage:
//   node scripts/perf-baseline.mjs <condition> [--duration <ms>] [--url <url>] [--out <path>]
//
// Conditions:
//   empty     about:blank ceiling reference (display refresh cap)
//   idle      full command center, particle sphere idle (morph=0)
//   face      sphere + face morph (morph=1)
//   speaking  sphere + face + audio response (morph=1, amp=0.9)
//   strata    idle + Strata inference workload (external, GPU contention)
//   xtts      idle + XTTS synthesis workload (external, GPU contention)
//   both      idle + Strata + XTTS workloads
//   hidden    idle, tab hidden ~3s then restored (visibility behavior)
//
// Env overrides: ROCKY_UI_URL, DURATION_MS, ROCKY_CHANNEL, ROCKY_GL,
//                STRATA_URL, XTTS_URL, ROCKY_MODEL
// Every metric is MEASURED. Draw calls / materials / passes are DERIVED from
// source separately (gl.info instrumentation is dev-only). See report.
// ============================================================================
import { chromium } from "playwright";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");

const args = process.argv.slice(2);
const condition = args[0] || "idle";
const argVal = (flag, dflt) => {
  const i = args.indexOf(flag);
  return i >= 0 && args[i + 1] ? args[i + 1] : dflt;
};
const DURATION = parseInt(argVal("--duration", process.env.DURATION_MS || "12000"), 10);
const BASE = argVal("--url", process.env.ROCKY_UI_URL || "http://127.0.0.1:4173");
const STRATA = process.env.STRATA_URL || "http://127.0.0.1:8080";
const XTTS = process.env.XTTS_URL || "http://127.0.0.1:59720";
const MODEL = process.env.ROCKY_MODEL || "qwen4-35b-a3b-ud-iq4_xs";
const OUT = argVal(
  "--out",
  path.join(ROOT, "artifacts", `perf-${condition}-${Date.now()}.json`),
);

const COND = {
  empty: { blank: true },
  idle: { query: "?morph=0&amp=0" },
  face: { query: "?morph=1&amp=0" },
  speaking: { query: "?morph=1&amp=0.9" },
  strata: { query: "?morph=0&amp=0", workload: "strata" },
  xtts: { query: "?morph=0&amp=0", workload: "xtts" },
  both: { query: "?morph=0&amp=0", workload: "both" },
  hidden: { query: "?morph=0&amp=0", visibility: true },
};

// ---- per-GPU polling via nvidia-smi ----------------------------------------
function startGpuPoll(intervalMs = 500) {
  const samples = [];
  const t0 = Date.now();
  const child = spawn("nvidia-smi", [
    "--query-gpu=index,name,utilization.gpu,memory.used,memory.total",
    "--format=csv,noheader,nounits",
    "-lms", String(intervalMs),
  ]);
  let buf = "";
  child.stdout.on("data", (d) => {
    buf += d.toString();
    let nl;
    while ((nl = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, nl).trim();
      buf = buf.slice(nl + 1);
      if (!line) continue;
      const [index, name, util, memUsed, memTotal] = line.split(",").map((s) => s.trim());
      samples.push({
        t: Date.now() - t0,
        index: Number(index),
        name,
        util: Number(util),
        memUsed: Number(memUsed),
        memTotal: Number(memTotal),
      });
    }
  });
  child.on("error", () => {});
  return { samples, stop: () => { try { child.kill(); } catch {} } };
}

function summarizeGpu(samples) {
  const by = {};
  for (const s of samples) {
    (by[s.index] ||= { name: s.name, util: [], memUsed: [], memTotal: s.memTotal });
    by[s.index].util.push(s.util);
    by[s.index].memUsed.push(s.memUsed);
  }
  const out = {};
  for (const [idx, g] of Object.entries(by)) {
    const avg = (a) => a.reduce((s, x) => s + x, 0) / a.length;
    out[`gpu${idx}`] = {
      name: g.name,
      utilAvgPct: +avg(g.util).toFixed(1),
      utilMaxPct: Math.max(...g.util),
      memUsedAvgMiB: +avg(g.memUsed).toFixed(0),
      memUsedMaxMiB: Math.max(...g.memUsed),
      memTotalMiB: g.memTotal,
      samples: g.util.length,
    };
  }
  return out;
}

// ---- external workload triggers (run until deadline) -----------------------
function startWorkload(kind, deadlineMs) {
  const flag = { stop: false };
  const strataBody = JSON.stringify({
    model: MODEL,
    stream: false,
    max_tokens: 192,
    messages: [{ role: "user", content: "Count from one to two hundred, one number per line." }],
  });
  const xttsBody = JSON.stringify({
    text: "Rocky here. All systems nominal. Rendering the particle sphere at full frame rate.",
  });
  async function loop(fn) {
    while (!flag.stop && Date.now() < deadlineMs) {
      try { await fn(); } catch { /* server busy — keep trying */ }
    }
  }
  if (kind === "strata" || kind === "both")
    loop(() => fetch(`${STRATA}/v1/chat/completions`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: strataBody,
    }));
  if (kind === "xtts" || kind === "both")
    loop(() => fetch(`${XTTS}/`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: xttsBody,
    }));
  return { stop: () => { flag.stop = true; } };
}

// ---- frame-time + memory + long-task sampler (runs in page) ---------------
function sampler(dur) {
  return new Promise((resolve) => {
    const deltas = [];
    const longTasks = [];
    const memSamples = [];
    const profileSamples = [];
    let last = performance.now();
    const t0 = last;
    let po;
    try {
      po = new PerformanceObserver((list) => {
        for (const e of list.getEntries()) longTasks.push({ start: Math.round(e.startTime - t0), dur: +e.duration.toFixed(1) });
      });
      po.observe({ entryTypes: ["longtask"] });
    } catch { /* longtask unsupported */ }
    const memInt = setInterval(() => {
      if (performance.memory)
        memSamples.push({ t: Math.round(performance.now() - t0), usedMiB: +(performance.memory.usedJSHeapSize / 1048576).toFixed(1), totalMiB: +(performance.memory.totalJSHeapSize / 1048576).toFixed(1) });
    }, 1000);
    // Phase E: poll the rendering-quality profile badge so we can see whether the
    // measured frame-time state machine engaged (cinematic <-> operations) during
    // the window. Badge text is the store-driven profile label.
    const profInt = setInterval(() => {
      const el = document.querySelector('[data-testid="render-profile"]');
      profileSamples.push({
        t: Math.round(performance.now() - t0),
        profile: el ? el.textContent.trim() : null,
      });
    }, 500);
    function frame(t) {
      deltas.push(+(t - last).toFixed(3));
      last = t;
      if (t - t0 < dur) requestAnimationFrame(frame);
      else {
        clearInterval(memInt);
        clearInterval(profInt);
        if (po) po.disconnect();
        resolve({ deltas, longTasks, memSamples, profileSamples, elapsed: t - t0 });
      }
    }
    requestAnimationFrame(frame);
  });
}

function stats(deltas) {
  const d = deltas.slice(2).filter((x) => x > 0).sort((a, b) => a - b); // drop warmup
  if (!d.length) return null;
  const avg = d.reduce((s, x) => s + x, 0) / d.length;
  const p95 = d[Math.min(d.length - 1, Math.floor(d.length * 0.95))];
  const p99 = d[Math.min(d.length - 1, Math.floor(d.length * 0.99))];
  return {
    frames: d.length,
    avgMs: +avg.toFixed(3),
    p95Ms: +p95.toFixed(3),
    p99Ms: +p99.toFixed(3),
    worstMs: +d[d.length - 1].toFixed(3),
    bestMs: +d[0].toFixed(3),
    fpsAvg: +(1000 / avg).toFixed(2),
    fpsP95: +(1000 / p95).toFixed(2),
    over16_7ms: d.filter((x) => x > 16.7).length,
    over33ms: d.filter((x) => x > 33).length,
  };
}

async function main() {
  const cfg = COND[condition];
  if (!cfg) { console.error(`unknown condition: ${condition}. valid: ${Object.keys(COND).join("|")}`); process.exit(2); }
  const url = cfg.blank ? "about:blank" : BASE + cfg.query;

  const browser = await chromium.launch({
    headless: true,
    channel: process.env.ROCKY_CHANNEL || "msedge",
    args: [
      "--enable-webgl", "--ignore-gpu-blocklist",
      "--use-gl=angle", "--use-angle=d3d11",
      "--autoplay-policy=no-user-gesture-required",
      "--disable-gpu-sandbox", "--no-sandbox",
    ],
  });
  const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();

  const result = {
    condition, url, durationMs: DURATION,
    startedAt: new Date().toISOString(),
    harness: "perf-baseline.mjs v1",
    measurements: {},
  };

  await page.goto(url, { waitUntil: "domcontentloaded" });
  if (!cfg.blank) await page.waitForTimeout(4000); // shader compile + settle

  // WebGL renderer identity (fresh canvas probe — reflects the browser's GPU)
  try {
    result.measurements.webgl = await page.evaluate(() => {
      const c = document.createElement("canvas");
      const gl = c.getContext("webgl2") || c.getContext("webgl");
      if (!gl) return { error: "no webgl context" };
      const dbg = gl.getExtension("WEBGL_debug_renderer_info");
      return dbg
        ? { vendor: gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL), renderer: gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL), version: gl.getParameter(gl.VERSION) }
        : { error: "WEBGL_debug_renderer_info unavailable" };
    });
  } catch (e) { result.measurements.webgl = { error: String(e) }; }

  // app state (production: __ROCKY_RENDER__ undefined — expected)
  if (!cfg.blank) {
    try {
      result.measurements.app = await page.evaluate(() => {
        const c = document.querySelector("canvas");
        return {
          canvas: c ? { cssW: c.clientWidth, cssH: c.clientHeight, attrW: c.width, attrH: c.height } : null,
          rockyInstrumentation: window.__ROCKY_RENDER__ ? { ...window.__ROCKY_RENDER__ } : null,
          ready: window.__ROCKY_RENDER_READY__ === true,
        };
      });
    } catch (e) { result.measurements.app = { error: String(e) }; }
  }

  const gpu = startGpuPoll(500);
  let wl = null;
  if (cfg.workload) wl = startWorkload(cfg.workload, Date.now() + DURATION + 3000);

  // visibility: hide via a second foreground tab, restore after the window
  let visNote = null;
  if (cfg.visibility) {
    try {
      const page2 = await ctx.newPage();
      await page2.goto("about:blank");
      await page2.bringToFront();          // page1 -> hidden (real visibilitychange)
      await page.waitForTimeout(3000);
      visNote = { hiddenForMs: 3000, restored: false };
      await page.bringToFront();           // restore page1
      visNote.restored = true;
      await page.waitForTimeout(500);
      await page2.close();
      result.measurements.visibility = visNote;
    } catch (e) { result.measurements.visibility = { error: String(e) }; }
  }

  const frameData = await page.evaluate(sampler, DURATION);
  await page.waitForTimeout(300);
  gpu.stop();
  if (wl) wl.stop();

  const st = stats(frameData.deltas);
  result.measurements.frameTime = st
    ? { ...st, elapsedMs: Math.round(frameData.elapsed), hiddenCondition: !!cfg.visibility }
    : { error: "no frame samples" };
  result.measurements.memory = frameData.memSamples;
  // Phase E: rendering-quality profile timeline (null badge = profile UI absent,
  // e.g. empty/about:blank condition).
  result.measurements.profileTimeline = frameData.profileSamples;
  result.measurements.longTasks = {
    count: frameData.longTasks.length,
    maxMs: frameData.longTasks.length ? Math.max(...frameData.longTasks.map((x) => x.dur)) : 0,
    top5: frameData.longTasks.sort((a, b) => b.dur - a.dur).slice(0, 5),
  };
  result.measurements.gpuRaw = gpu.samples;
  result.measurements.gpuSummary = summarizeGpu(gpu.samples);

  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify(result, null, 2));

  // Phase E: final profile + any transitions observed during the window.
  const tl = result.measurements.profileTimeline || [];
  const seen = [];
  for (const s of tl) if (s.profile && seen[seen.length - 1] !== s.profile) seen.push(s.profile);
  const summary = {
    condition,
    fpsAvg: result.measurements.frameTime?.fpsAvg,
    fpsP95: result.measurements.frameTime?.fpsP95,
    avgMs: result.measurements.frameTime?.avgMs,
    p95Ms: result.measurements.frameTime?.p95Ms,
    worstMs: result.measurements.frameTime?.worstMs,
    frames: result.measurements.frameTime?.frames,
    renderer: result.measurements.webgl?.renderer,
    finalProfile: seen.length ? seen[seen.length - 1] : null,
    profileSequence: seen,
    gpu: result.measurements.gpuSummary,
    longTasks: result.measurements.longTasks?.count,
    out: path.relative(ROOT, OUT),
  };
  console.log(JSON.stringify(summary, null, 2));
  await browser.close();
  process.exit(0); // background workload fetches must not keep the process alive
}

main().catch((e) => { console.error("FATAL", e); process.exit(1); });