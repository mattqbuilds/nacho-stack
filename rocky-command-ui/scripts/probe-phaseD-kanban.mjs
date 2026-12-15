// ============================================================================
// PHASE D INTEGRATION PROBE — live kanban against rocky-ops through the Vite
// proxy. Verifies (without touching assertions of existing gates):
//   1. Real tasks + rollup render in the Mission Control panel.
//   2. Polling cadence: ~1 request / 5s, NO duplicate loops.
//   3. Backend failure (route blocked): last snapshot preserved, badge STALE,
//      last-error visible, last-update timestamp shown.
//   4. Recovery (route unblocked): badge returns to LIVE, data refreshes.
//   5. Mock mission section stays explicitly badged MOCK · PROTOTYPE.
// Usage: node scripts/probe-phaseD-kanban.mjs [baseUrl]
// ============================================================================
import { chromium } from "playwright";

const BASE = process.argv[2] || "http://127.0.0.1:5173";
const results = [];
const errors = [];
function check(name, ok, detail = "") {
  results.push({ name, ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? ` — ${detail}` : ""}`);
}

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  page.on("pageerror", (e) => errors.push(String(e)));

  // Count snapshot requests to prove a single polling loop.
  let snapReqs = 0;
  page.on("request", (r) => {
    if (r.url().includes("/ops/api/snapshot")) snapReqs++;
  });

  // ---- 1. Live load --------------------------------------------------------
  await page.goto(BASE, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, { timeout: 120_000 }).catch(() => {});
  // Wait for the first successful poll to land in the DOM.
  await page.waitForSelector("[data-kanban-list] [data-kanban-task]", { timeout: 30_000 });
  await page.waitForTimeout(1500);

  const badge = await page.textContent("header ~ * , body").catch(() => "");
  const panelTxt = await page.evaluate(() => {
    // Mission Control panel text
    const panels = [...document.querySelectorAll("section, div")];
    const el = panels.find((p) => p.textContent?.includes("HERMES KANBAN"));
    return el ? el.closest("[class*='panel'], section")?.textContent ?? el.textContent : "";
  });
  check("1a. kanban task rows rendered", (await page.$$("[data-kanban-task]")).length > 0,
    `${(await page.$$("[data-kanban-task]")).length} rows visible`);
  check("1b. LIVE badge shown on Mission Control", /LIVE/.test(panelTxt) || /LIVE/.test(await page.textContent("body")),
    "source state LIVE after first success");

  // Rollup counts must match the backend, not invented numbers.
  const backend = await (await fetch(`${BASE}/ops/api/snapshot`)).json();
  const bk = backend.sources["hermes.kanban"].view;
  const totalTile = await page.evaluate(() => {
    const el = [...document.querySelectorAll("div")].find((d) => d.textContent?.trim() === "TOTAL" && d.previousElementSibling);
    return el?.previousElementSibling?.textContent?.trim();
  });
  check("1c. TOTAL tile matches backend rollup", String(bk.rollup.total) === String(totalTile) || totalTile === String(Math.trunc(bk.rollup.total)),
    `backend=${bk.rollup.total} ui=${totalTile}`);

  // ---- 2. Polling cadence / no duplicate loops -----------------------------
  const reqsBefore = snapReqs;
  await page.waitForTimeout(11_000); // ~2 poll cycles
  const delta = snapReqs - reqsBefore;
  check("2. single polling loop (~1 req/5s)", delta >= 1 && delta <= 3, `${delta} requests in 11s (expect 2-3)`);

  // ---- 3. Backend failure: preserve snapshot, show STALE -------------------
  await page.route("**/ops/api/snapshot", (route) => route.abort("failed"));
  await page.waitForTimeout(13_000); // >= 2 failed polls (STALE threshold)
  const bodyTxt = await page.textContent("body");
  const rowsAfterFail = (await page.$$("[data-kanban-task]")).length;
  check("3a. last snapshot preserved on failure", rowsAfterFail > 0, `${rowsAfterFail} rows still rendered`);
  check("3b. STALE badge visible", /STALE/.test(bodyTxt), "source state degrades to STALE honestly");
  check("3c. last-error line visible", /last error/i.test(bodyTxt), "most recent error surfaced");
  check("3d. last-update timestamp still shown", /last update .* ago/.test(bodyTxt), "stale age visible");

  // ---- 4. Recovery ----------------------------------------------------------
  await page.unroute("**/ops/api/snapshot");
  await page.waitForTimeout(8_000); // next successful poll
  const bodyTxt2 = await page.textContent("body");
  check("4. recovery restores LIVE", /LIVE/.test(bodyTxt2) && !/last error/i.test(bodyTxt2),
    "auto-recovery after poll success");

  // ---- 5. Mock section never labeled live ----------------------------------
  const mockBadged = await page.evaluate(() => {
    const el = [...document.querySelectorAll("span")].find((s) => s.textContent?.includes("MOCK · PROTOTYPE"));
    return !!el;
  });
  check("5. mock mission explicitly badged MOCK · PROTOTYPE", mockBadged, "prototype data never presented as live");

  check("6. no page errors", errors.length === 0, errors.slice(0, 3).join(" | "));
} finally {
  await browser.close();
}

const pass = results.every((r) => r.ok);
console.log(`\nPHASE-D-PROBE: ${pass ? "PASS" : "FAIL"} (${results.filter((r) => r.ok).length}/${results.length})`);
process.exit(pass ? 0 : 1);