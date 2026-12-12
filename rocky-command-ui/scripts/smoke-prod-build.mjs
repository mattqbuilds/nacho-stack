// Production smoke test: serve dist/ and confirm the app boots clean with
// debug instrumentation gated out (constraint: dev-only in production builds).
// Usage: node scripts/smoke-prod-build.mjs   (expects `vite preview` on :4173)
import { chromium } from "playwright";

const URL = process.env.ROCKY_UI_URL || "http://127.0.0.1:4173/";
const channel = process.env.ROCKY_CHANNEL || undefined;
const browser = await chromium.launch({
  headless: true,
  channel,
  args: ["--enable-webgl", "--use-gl=angle", "--use-angle=d3d11"],
});
const context = await browser.newContext({ viewport: { width: 1180, height: 675 } });
const page = await context.newPage();
const errors = [];
const notFound = [];
const badResponses = [];
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
page.on("pageerror", (e) => errors.push(String(e)));
context.on("response", (r) => {
  if (r.status() >= 400) badResponses.push(`${r.status()} ${r.url()}`);
  if (r.status() === 404) notFound.push(r.url());
});

// Debug params must be IGNORED in production — face must NOT snap on.
await page.goto(URL + "?morph=1&face=1&amp=1.0", { waitUntil: "networkidle" });
await page.waitForTimeout(4000);

const result = await page.evaluate(() => {
  // uPlot charts also create canvases — pick the largest (the R3F stage).
  const all = [...document.querySelectorAll("canvas")];
  const canvas = all.sort((a, b) => b.width * b.height - a.width * a.height)[0] ?? null;
  return {
    canvasCount: all.length,
    canvasPresent: Boolean(canvas),
    canvasSize: canvas ? [canvas.width, canvas.height] : null,
    instrumentationExposed:
      typeof window.__ROCKY_RENDER__ !== "undefined" &&
      window.__ROCKY_RENDER__ !== null,
    readyFlagSet: window.__ROCKY_RENDER_READY__ === true,
    bodyText: document.body.innerText.slice(0, 120),
  };
});

console.log(JSON.stringify({ url: URL, errors, notFound, badResponses, ...result }, null, 1));
await page.screenshot({ path: "artifacts/prod-smoke.png" });
await browser.close();
const pass =
  result.canvasPresent && !result.instrumentationExposed && errors.length === 0;
console.log(pass ? "SMOKE: PASS" : "SMOKE: FAIL");
process.exit(pass ? 0 : 1);