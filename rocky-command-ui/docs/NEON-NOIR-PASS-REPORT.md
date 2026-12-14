# Neon-Noir Visual Pass — Completion Report (NN-2…NN-8)

Date: 2026-12-13 · Branch: main · Scope: `rocky-command-ui` particle dashboard

## What changed

| Item | File(s) | Change |
|------|---------|--------|
| NN-2 | `src/components/SphereStage.tsx` | Fragment shader emissive raised (`0.5+vBright*0.55` → `0.72+vBright*0.85`, alpha `*0.65` → `*0.9`); Cinematic bloom 0.7@0.4 → 1.15@0.25 (smoothing 0.3) |
| NN-3 | `SphereStage.tsx`, `src/index.css` | Canvas clear color → pure `#000000`; `#root` noir vignette tightened (zenith/side glows pulled down ~30%) so stage black dominates |
| NN-4 | `SphereStage.tsx`, `src/index.css` | New `.stage-film` overlay over the canvas: 1px scanlines + edge vignette + slow cyan interference sweep (`crt-drift`, disabled under `prefers-reduced-motion`) |
| NN-5 | `src/components/OpsNav.tsx`, `src/index.css` | Drawer restyled `modal-glass rounded-t-2xl` → new `.holo-slab`: 3px corners, cyan emission border + hot top rail, corner emission ticks, scanline texture |
| NN-6 | `src/store.ts`, `OpsNav.tsx`, `SphereStage.tsx` | New `opsPanelOpen` store flag, mirrored by OpsNav; `CameraFit` pans camera y to −0.28 while a drawer is open so the face clears the slab. Pure translation — fov, fit math, proportions untouched |
| NN-7 | `OpsNav.tsx` | Drawer cap `max-h-[72vh]` → `max-h-[45vh]` |
| NN-8 | `src/index.css` | `.t-status`: tracking 0.08em → 0.14em + faint cyan phosphor glow (tabular nums already present) |

`faceData.ts` untouched. Particle morph=1 formation, jaw animation, quality profiles, hidden-tab suspension all preserved.

## Verification (2026-12-13, real GPU: ANGLE / RTX 3060 Ti / D3D11)

| Gate | Result |
|------|--------|
| `npm run build` (tsc --noEmit + vite) | PASS (only pre-existing >500 kB chunk warning) |
| `e2e-interaction.mjs` | PASS — morph=1.0, ttsHttp=[200], errors=[] |
| `verify-render-profile.mjs` | PASS — `"pass": true`, `"errors": []` |
| Perf idle (12s) | 60fps avg, worst 16.9ms, longTasks 0 |
| Perf speaking (10s) | 60fps avg, worst 16.8ms, longTasks 0 |
| Perf hidden (8s) | 60fps avg, worst 16.8ms, longTasks 0 |
| Drawer geometry probe (1080x1920) | 1 drawer, above tab strip, no overlap, toggle-off works, tab switch works |
| Tab/overflow probe | docOverflow 0px, drawer does not overflow top |
| After-shots ×5 resolutions | overflow=no at all; vision-analyzed 1228x2048 (portrait) and 1920x1080 (landscape): face bright cyan on black, 5-zone stack intact, rails undistorted, no clipping |

Artifacts: `artifacts/after-nn-*.png`, `artifacts/perf-idle-*.json`.

## Pending approval

None outstanding — committed and pushed as part of this pass (per standing nacho-stack convention).