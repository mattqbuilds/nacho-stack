// Deterministic render verification for rocky-command-ui.
// Usage: node scripts/verify-rocky-render.mjs [mode]
//   mode: sphere | mid | face | speaking  (default: face)
// Captures console/exceptions/failed requests, waits for the app-level
// render-ready marker (__ROCKY_RENDER_READY__) + N animation frames, then
// saves canvas + full-page screenshots and machine-readable diagnostics.

import { chromium } from "playwright";
import fs from "node:fs/promises";

const baseUrl = process.env.ROCKY_UI_URL || "http://127.0.0.1:5173";
const mode = process.argv[2] || "face";

const QUERY = {
  // Phase 3: face-up is the default resting state — sphere mode must pin morph=0.
  // NN-12: idle=0 freezes look-around/blink so capture-to-capture comparisons
  // (jaw_verify block matching) aren't polluted by random head rotations.
  sphere: "?morph=0&idle=0",
  mid: "?morph=0.5&idle=0",
  face: "?morph=1&amp=0&idle=0",
  amp1: "?morph=1&amp=1.0&idle=0",
  speaking: "?morph=1&amp=0.9&idle=0",
}[mode];
if (QUERY === undefined) {
  console.error(`unknown mode '${mode}' (sphere|mid|face|amp1|speaking)`);
  process.exit(2);
}

// ROCKY_CHANNEL=msedge → real Edge browser; ROCKY_GL=d3d11 → NVIDIA GPU
// instead of the deterministic SwiftShader software fallback.
const channel = process.env.ROCKY_CHANNEL || undefined;
const glBackend = (process.env.ROCKY_GL || "swiftshader").toLowerCase();
const browser = await chromium.launch({
  headless: true,
  channel,
  args: [
    "--enable-webgl",
    "--use-gl=angle",
    `--use-angle=${glBackend}`,
  ],
});

const page = await browser.newPage({
  viewport: { width: 1920, height: 1080 },
  deviceScaleFactor: 1,
});

const logs = [];
page.on("console", (msg) =>
  logs.push({ type: msg.type(), text: msg.text() }),
);
page.on("pageerror", (error) =>
  logs.push({ type: "PAGE_ERROR", text: error.stack || error.message }),
);
page.on("requestfailed", (request) =>
  logs.push({
    type: "REQUEST_FAILED",
    url: request.url(),
    error: request.failure()?.errorText,
  }),
);
page.on("response", (response) => {
  if (response.status() >= 400) {
    logs.push({
      type: "HTTP_ERROR",
      status: response.status(),
      url: response.url(),
    });
  }
});

let exitCode = 0;
try {
  await page.goto(`${baseUrl}/${QUERY}`, {
    waitUntil: "domcontentloaded",
    timeout: 30000,
  });

  // Wait for the React Three Fiber canvas to exist and be visible.
  await page.locator("canvas").first().waitFor({ state: "visible", timeout: 30000 });

  // Fonts + non-zero canvas size + 60 animation frames (stabilization only).
  await page.evaluate(async () => {
    await document.fonts.ready;
    const canvas = document.querySelector("canvas");
    if (!canvas) throw new Error("canvas not found");
    await new Promise((resolve) => {
      const check = () =>
        canvas.width > 0 && canvas.height > 0
          ? resolve(null)
          : requestAnimationFrame(check);
      check();
    });
    for (let i = 0; i < 60; i++) {
      await new Promise(requestAnimationFrame);
    }
  });

  // App-level readiness marker (set by SphereStage instrumentation).
  const ready = await page
    .waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, {
      timeout: 20000,
    })
    .then(() => true)
    .catch(() => false);
  if (!ready) {
    logs.push({
      type: "WARNING",
      text: "__ROCKY_RENDER_READY__ marker never appeared",
    });
    exitCode = 1;
  }

  const diagnostics = await page.evaluate(() => {
    const canvas = document.querySelector("canvas");
    const rect = canvas.getBoundingClientRect();
    // Probe context to record which GPU backend ANGLE actually selected.
    let renderer = null;
    try {
      const probe = document.createElement("canvas");
      const g = probe.getContext("webgl2");
      const ext = g && g.getExtension("WEBGL_debug_renderer_info");
      if (ext) renderer = g.getParameter(ext.UNMASKED_RENDERER_WEBGL);
    } catch { /* probe unavailable */ }
    return {
      gpuRenderer: renderer,
      canvas: {
        width: canvas.width,
        height: canvas.height,
        clientWidth: rect.width,
        clientHeight: rect.height,
        aspect: rect.width / rect.height,
      },
      rocky: window.__ROCKY_RENDER__ || null,
      events: window.__ROCKY_EVENTS__ || [],
      ready: window.__ROCKY_RENDER_READY__ === true,
      search: window.location.search,
    };
  });

  await fs.mkdir("artifacts", { recursive: true });
  await page.locator("canvas").first().screenshot({
    path: `artifacts/${mode}-canvas.png`,
    animations: "disabled",
    timeout: 60000,
  });
  await page.screenshot({ path: `artifacts/${mode}-full.png` });
  await fs.writeFile(
    `artifacts/${mode}-diagnostics.json`,
    JSON.stringify({ mode, query: QUERY, diagnostics, logs }, null, 2),
  );

  console.log(
    JSON.stringify({ mode, ready, diagnostics, logCount: logs.length }, null, 2),
  );
} catch (err) {
  console.error("FATAL:", err.stack || err.message);
  await fs.mkdir("artifacts", { recursive: true });
  await fs.writeFile(
    `artifacts/${mode}-diagnostics.json`,
    JSON.stringify({ mode, fatal: String(err), logs }, null, 2),
  );
  exitCode = 1;
} finally {
  await browser.close();
}
process.exit(exitCode);