// NN-15 typography gate: verify the three-role type system actually renders.
// Usage: node scripts/verify-typography.mjs [url]
// Checks computed font-family per role, document.fonts load state, vertical
// overflow at the 5 target resolutions, and console errors.
import { chromium } from "playwright-core";

const URL = process.argv[2] || "http://127.0.0.1:5173/";
const RES = [
  [1228, 2048, "portrait-desktop"],
  [1440, 2560, "portrait-large"],
  [1920, 1080, "landscape"],
  [2048, 1014, "wide-landscape"],
  [1366, 768, "compact-landscape"],
];

const browser = await chromium.launch({
  args: ["--use-gl=angle", "--enable-unsafe-swiftshader"],
});

let allPass = true;
for (const [w, h, label] of RES) {
  const page = await browser.newPage({ viewport: { width: w, height: h } });
  const errors = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text().slice(0, 200)));
  page.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));
  await page.goto(URL, { waitUntil: "domcontentloaded" });
  await page
    .waitForFunction(() => window.__ROCKY_RENDER_READY__ === true, { timeout: 120_000 })
    .catch(() => console.log(`  (ready-flag timeout at ${w}x${h})`));
  await page.waitForTimeout(2500);

  const m = await page.evaluate(() => {
    // Some role classes only render conditionally (.t-msg needs a live chat
    // message; .t-stat-lg lives in the closed Hardware drawer). Inject a
    // temporary element so the gate measures the CSS rule, not DOM presence.
    const probe = document.createElement("div");
    probe.className = "__nn15_probe";
    probe.style.cssText = "position:absolute;left:-9999px;top:0;visibility:hidden";
    document.body.appendChild(probe);
    const famOf = (cls) => {
      let el = document.querySelector("." + cls);
      let injected = false;
      if (!el) {
        el = document.createElement("span");
        el.className = cls;
        el.textContent = "0";
        probe.appendChild(el);
        injected = true;
      }
      const cs = getComputedStyle(el);
      const out = {
        family: cs.fontFamily.split(",")[0].replace(/"/g, ""),
        tracking: cs.letterSpacing,
        tabNums: cs.fontVariantNumeric,
        glow: cs.textShadow,
        injected,
      };
      return out;
    };
    const de = document.documentElement;
    const roles = {};
    for (const cls of ["t-app", "panel-title", "t-label", "t-status", "t-msg", "t-meta", "t-bar", "t-stat-lg"]) {
      roles[cls] = famOf(cls);
    }
    probe.remove();
    return {
      overflowY: de.scrollHeight - innerHeight,
      overflowX: de.scrollWidth - innerWidth,
      fonts: {
        orbitronLoaded: document.fonts.check('700 17px "Orbitron"'),
        rajdhaniLoaded: document.fonts.check('600 12px "Rajdhani"'),
        jbmonoLoaded: document.fonts.check('400 13px "JetBrains Mono"'),
      },
      roles,
    };
  });

  const r = m.roles;
  const checks = [
    ["orbitron loaded", m.fonts.orbitronLoaded === true],
    ["rajdhani loaded", m.fonts.rajdhaniLoaded === true],
    ["jetbrains-mono loaded", m.fonts.jbmonoLoaded === true],
    [".t-app -> Orbitron", r["t-app"].family === "Orbitron"],
    [".panel-title -> Orbitron", r["panel-title"].family === "Orbitron"],
    [".t-label -> Rajdhani", r["t-label"].family === "Rajdhani"],
    [".t-status -> Rajdhani", r["t-status"].family === "Rajdhani"],
    [".t-msg -> JetBrains Mono", r["t-msg"].family === "JetBrains Mono"],
    [".t-meta -> JetBrains Mono", r["t-meta"].family === "JetBrains Mono"],
    [".t-bar -> JetBrains Mono", r["t-bar"].family === "JetBrains Mono"],
    [".t-stat-lg -> JetBrains Mono", r["t-stat-lg"].family === "JetBrains Mono"],
    [".t-stat-lg tabular-nums", r["t-stat-lg"].tabNums.includes("tabular-nums")],
    [".t-meta tabular-nums", r["t-meta"].tabNums.includes("tabular-nums")],
    [".t-stat-lg glow", r["t-stat-lg"].glow !== "none"],
    // Stage C §3 scale: label 11px × 0.12em = 1.32px (was 1.44px @ 12px).
    ["label tracking 0.12em", r["t-label"].tracking === "1.32px"],
    ["status tracking 0.12em", r["t-status"].tracking === "1.44px"],
    ["title tracking 0.06em", r["panel-title"].tracking === "0.78px"],
    ["no vertical overflow", m.overflowY <= 0],
    ["no horizontal overflow", m.overflowX <= 0],
    ["no console errors", errors.length === 0],
  ];
  const fails = checks.filter(([, ok]) => !ok);
  allPass &&= fails.length === 0;
  console.log(
    `${label} ${w}x${h}: ${fails.length === 0 ? "PASS" : "FAIL"} | ` +
      `overflowY=${m.overflowY}px overflowX=${m.overflowX}px | ` +
      `tracking label=${r["t-label"].tracking} status=${r["t-status"].tracking} title=${r["panel-title"].tracking}`,
  );
  for (const [name, ok] of checks) if (!ok) console.log(`  FAIL: ${name}`);
  if (errors.length) console.log(`  console errors: ${errors.slice(0, 3).join(" | ")}`);
  await page.close();
}

await browser.close();
console.log(allPass ? "\nNN-15 TYPOGRAPHY GATE: ALL PASS" : "\nNN-15 TYPOGRAPHY GATE: FAILURES PRESENT");
process.exit(allPass ? 0 : 1);