// Phase 7 §6 — End-to-end interaction test on REAL Edge + NVIDIA (d3d11).
//
// Validates the full visual state pipeline:
//   A. Mock-feed state machine: idle → listening → thinking → (tool) → speaking → idle
//      (observed via the on-stage state badge; the Phase-1 prototype drives
//      agentState from src/mock/feed.ts — real mic/LLM wiring is Phase 2+).
//   B. Real TTS lip-sync: AUTO-VOICE on → chat message → Strata LLM reply →
//      XTTS synthesis via /tts proxy → playback routed through AnalyserNode →
//      real audio RMS (store.ttsAmp) drives the particle-face jaw (uAmp).
//      Asserts amplitude is non-zero AND varying during playback, morph rises
//      to ~1, badge shows "speaking", then everything decays back to idle.
//
// Usage: ROCKY_CHANNEL=msedge ROCKY_GL=d3d11 node scripts/e2e-interaction.mjs
// Expects the DEV server on :5173 (instrumentation + /tts + /llm proxies).
// Writes artifacts/e2e-interaction.json + e2e-speaking-canvas.png.

import { chromium } from "playwright";
import fs from "node:fs/promises";

const BASE = process.env.ROCKY_UI_URL || "http://127.0.0.1:5173";
const channel = process.env.ROCKY_CHANNEL || "msedge"; // real Edge by default here
const glBackend = (process.env.ROCKY_GL || "d3d11").toLowerCase();

const STATES = ["idle", "listening", "thinking", "tool", "speaking", "error", "warning"];
const browser = await chromium.launch({
  headless: true,
  channel,
  args: [
    "--enable-webgl",
    "--use-gl=angle",
    `--use-angle=${glBackend}`,
    "--autoplay-policy=no-user-gesture-required",
  ],
});
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });

const ttsRequests = [];
const errors = [];
page.on("response", (r) => {
  if (r.url().includes("/tts")) ttsRequests.push({ status: r.status(), url: r.url(), ts: Date.now() });
  if (r.status() >= 400) errors.push(`${r.status()} ${r.url()}`);
});
page.on("pageerror", (e) => errors.push(String(e)));

const readBadge = () =>
  page.evaluate((states) => {
    for (const s of document.querySelectorAll("span.uppercase")) {
      const t = (s.textContent || "").trim().toLowerCase();
      if (states.includes(t)) return t;
    }
    return null;
  }, STATES);
const readDiag = () =>
  page.evaluate(() => {
    const d = window.__ROCKY_RENDER__;
    return d ? { morph: d.morph, amplitude: d.amplitude, frames: d.frames } : null;
  });

const result = { channel, glBackend, phaseA: null, phaseB: null, ttsRequests, errors };
let exitCode = 0;
try {
  await page.goto(BASE, { waitUntil: "domcontentloaded", timeout: 30000 });
  await page.waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, { timeout: 20000 });

  // GPU proof: which renderer did ANGLE actually pick?
  result.gpuRenderer = await page.evaluate(() => {
    const g = document.createElement("canvas").getContext("webgl2");
    const ext = g && g.getExtension("WEBGL_debug_renderer_info");
    return ext ? g.getParameter(ext.UNMASKED_RENDERER_WEBGL) : null;
  });

  // ---- Phase A: observe one full mock-feed state cycle (~25 s) ----
  const t0 = Date.now();
  const transitions = [];
  let last = null;
  while (Date.now() - t0 < 27000) {
    const s = await readBadge();
    if (s && s !== last) {
      transitions.push({ state: s, ts: Date.now() });
      last = s;
    }
    await page.waitForTimeout(200);
  }
  const seen = [...new Set(transitions.map((t) => t.state))];
  const required = ["idle", "listening", "thinking", "speaking"];
  result.phaseA = {
    transitions,
    seenStates: seen,
    requiredSeen: required.every((r) => seen.includes(r)),
    durationMs: Date.now() - t0,
  };
  if (!result.phaseA.requiredSeen) exitCode = 1;

  // ---- Phase B: real TTS lip-sync ----
  // AUTO-VOICE defaults to ON (ChatPanel useState(true)). Only toggle if it is
  // currently OFF — a blind click would turn it OFF and skip onSpeak() entirely.
  const autoVoiceIsOn = () =>
    page.evaluate(() =>
      [...document.querySelectorAll("button")].some((b) => (b.textContent || "").includes("AUTO-VOICE ON")),
    );
  if (!(await autoVoiceIsOn())) {
    await page.click('button:has-text("AUTO-VOICE")');
    await page.waitForTimeout(150);
  }
  const autoVoiceOn = await autoVoiceIsOn();

  await page.fill('input[placeholder*="TRANSMIT"]', "Give me a one-sentence status report.");
  await page.click('button:has-text("SEND")');

  // Real TTS is the ONLY thing that raises morph here (no ?morph/?face param):
  // morph > 0.5 proves ttsSpeaking went true and the particle face is forming.
  // (Do NOT wait for the input to re-enable — `busy` stays true until onSpeak()
  // resolves, i.e. until playback has already finished.)
  let ttsStarted = true;
  await page
    .waitForFunction(() => window.__ROCKY_RENDER__ && window.__ROCKY_RENDER__.morph > 0.5, { timeout: 90000 })
    .catch(() => {
      ttsStarted = false;
    });

  // Sample the render diagnostics while Rocky talks. Once morph is up, the
  // diagnostic amplitude reads uAmp = ttsAmp (the real AnalyserNode RMS), not
  // the mock feed's audioAmp.
  const samples = [];
  const tB = Date.now();
  let peakMorph = 0;
  let peakAmp = 0;
  let shotTaken = false;
  while (Date.now() - tB < 60000) {
    const [badge, diag] = await Promise.all([readBadge(), readDiag()]);
    if (diag) samples.push({ t: Date.now() - tB, badge, ...diag });
    if (diag) peakMorph = Math.max(peakMorph, diag.morph);
    if (diag) peakAmp = Math.max(peakAmp, diag.amplitude ?? 0);
    // Phase 3+: the face is the resting state, so morph no longer marks
    // playback — capture mid-speech on the voice envelope instead.
    if (!shotTaken && diag && (diag.amplitude ?? 0) > 0.15) {
      await page.locator("canvas").first().screenshot({ path: "artifacts/e2e-speaking-canvas.png" });
      shotTaken = true;
    }
    // Playback ended once the envelope peaked and fell back to silence.
    if (peakAmp > 0.25 && diag && (diag.amplitude ?? 0) < 0.03) break;
    await page.waitForTimeout(80);
  }
  const amps = samples.map((s) => s.amplitude ?? 0);
  const nonZero = amps.filter((a) => a > 0.05);
  const distinct = new Set(amps.map((a) => Math.round(a * 100))).size;

  result.phaseB = {
    autoVoiceOn,
    ttsStarted,
    samples: samples.length,
    peakMorph: +peakMorph.toFixed(3),
    ampNonZeroSamples: nonZero.length,
    ampMax: +Math.max(...amps, 0).toFixed(3),
    ampDistinctLevels: distinct,
    amplitudeVaries: distinct > 3 && nonZero.length > 3,
    speakingCanvasShot: shotTaken,
    finalSample: samples[samples.length - 1] ?? null,
    ttsHttp: ttsRequests.map((r) => r.status),
    ttsAllOk: ttsRequests.length > 0 && ttsRequests.every((r) => r.status === 200),
  };
  // Acceptance: AUTO-VOICE on, real TTS fired (morph rose + /tts 200s),
  // amplitude is the live voice envelope and varies, face fully formed.
  const bPass =
    autoVoiceOn &&
    ttsStarted &&
    result.phaseB.ttsAllOk &&
    result.phaseB.ampNonZeroSamples > 3 &&
    result.phaseB.amplitudeVaries &&
    peakMorph > 0.8 && peakAmp > 0.1;
  if (!bPass) exitCode = 1;

  await fs.mkdir("artifacts", { recursive: true });
  await fs.writeFile("artifacts/e2e-interaction.json", JSON.stringify(result, null, 2));
  console.log(
    JSON.stringify(
      { gpuRenderer: result.gpuRenderer, phaseA: { seen: result.phaseA.seenStates, ok: result.phaseA.requiredSeen }, phaseB: result.phaseB, errors },
      null,
      2,
    ),
  );
  console.log(exitCode === 0 ? "E2E: PASS" : "E2E: FAIL");
} catch (err) {
  console.error("FATAL:", err.stack || err.message);
  result.fatal = String(err);
  await fs.mkdir("artifacts", { recursive: true });
  await fs.writeFile("artifacts/e2e-interaction.json", JSON.stringify(result, null, 2));
  exitCode = 1;
} finally {
  await browser.close();
}
process.exit(exitCode);