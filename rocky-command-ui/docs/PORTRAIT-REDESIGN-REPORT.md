# Rocky Command Center — Portrait Responsive Redesign: Completion Report

**Date:** 2026-12-13 · **Branch:** `main` @ `ba7afe5` (+1 uncommitted fix, see §6)
**Scope:** Portrait-desktop usability (1228×2048 primary) with zero landscape regressions.

---

## 1. Root-cause analysis

The original layout was a fixed three-column desktop arrangement (left ops rail · center stage · right telemetry rail) with a full-height header and single-row footer. On a portrait monitor (1228×2048, and the 2160-wide Dell S2725QS at 1.35 zoom) this failed because:

1. **Header wrapped** — nav items + status chips exceeded the narrow width and consumed 2–3 rows.
2. **Side rails consumed vertical space** — two 360–380px columns beside a narrow center stage left the particle viz cramped and the chat pushed below the fold.
3. **Particle stage had no height cap** — the canvas stretched to fill remaining height, distorting camera framing and forcing page scroll.
4. **Operational panels (Mission/Approvals/Activity/Hardware/Voice/Vision) had no portrait home** — they were rail-bound, so portrait users either scrolled endlessly or lost access.
5. **Zoom breakpoint mismatch** — the 2100px zoom threshold didn't cover 2160-wide portrait displays, leaving UI elements too small.
6. **Ops drawer overlapped the tab strip/footer** — the bottom-anchored drawer was covered by higher-z chrome.

## 2. Solution architecture

- **Portrait = 5-zone vertical stack:** compact 48px header → height-capped particle stage (aspect-fitted camera, no crop/squash) → bounded chat dock (22% of vh, persistent input, internal scroll) → OpsNav tab strip → two-row compact footer.
- **OpsNav drawer** (`src/components/OpsNav.tsx`, new): bottom-anchored overlay (z-40, above tab strip z-50 gap handled by measured `navH` offset), 6 tabs with pending-approval count + high-risk ⚠ + unacked-alert badges, focus management, Escape-to-close, same-tab toggle. Panels render through the shared zustand store, so state is preserved between rails (landscape) and drawer (portrait).
- **Landscape protected:** rails, rail tabs, and panel geometry untouched; `@media (orientation: portrait)` gates portrait-only rules; a Tailwind v4 layering workaround (unlayered `.rail-tab { display: none }`) hides rail tabs in portrait.
- **Zoom:** threshold moved to 2100px (1.35×) so 2160-wide portrait displays render at usable size; 3200px → 1.8× retained.
- **Preserved (per acceptance constraints):** particle engine, morph=1 face formation, audio-reactive jaw, Cinematic/Operations profiles + auto-degradation, hidden-tab suspension, `faceData.ts` untouched, no invented telemetry, no cloud deps, no service/config changes.

## 3. Files changed (committed)

| Commit | Subject | Files |
|---|---|---|
| `3b20ee8` | feat: portrait layout + OpsNav drawer, responsive chat, compact header/footer | `App.tsx`, `ChatPanel.tsx`, `OpsNav.tsx` (new), `Panels.tsx`, `SphereStage.tsx`, `index.css`, `store.ts` (+7 more, 1552 ins/179 del) |
| `ad90356` | fix: aspect-fitted camera, centered chat empty state, two-row footer | `App.tsx`, `ChatPanel.tsx`, `SphereStage.tsx` |
| `554a6a5` | fix: zoom threshold 2100px, kill chat dead-band, neon-noir pass | `App.tsx`, `index.css` |
| `ad0168a` | fix: fit all panels at 1080p, halve portrait chat dock, fix OpsNav tab toggle | `App.tsx`, `OpsNav.tsx`, `Panels.tsx`, `index.css` |
| `ba7afe5` | fix: lift portrait ops drawer above tab strip and footer | `OpsNav.tsx` |

## 4. Verification evidence (all on HEAD, real GPU: ANGLE / NVIDIA RTX 3060 Ti D3D11, Edge channel)

### Build
- `npm run build` — **PASS**: `tsc --noEmit` clean, vite v7.3.8 built in 3.41s. Output: `index.html` 0.59 kB, CSS 37.00 kB, JS 3,053.38 kB (gzip 875.72 kB). Chunk-size warning (>500 kB) is pre-existing, non-blocking.

### E2E interaction (`scripts/e2e-interaction.mjs`) — **PASS**
- Phase A: all 5 render states observed (idle, listening, thinking, tool, speaking).
- Phase B (real voice path): `autoVoiceOn=true`, `ttsStarted=true`, 155 audio samples, **peakMorph=1.0**, **amplitudeVaries=true** (19 distinct levels, max 0.683), TTS HTTP **200**, console errors **[]**.

### Render profile (`scripts/verify-render-profile.mjs`) — **PASS** (`errors: []`, `pass: true`)
- T1/T2 profile checks, ops-preservation (morph=1 + audio reactive in both profiles), auto-trigger degradation: CINEMATIC → OPERATIONS under 7.5fps throttling (t=2.3s) → CINEMATIC recovery (t=5.7s), baseline 60fps.
- First run failed the console-error gate solely on a pre-existing React missing-`key` warning in `HardwarePanel`; fixed (§6) — re-run fully clean.

### Performance (`scripts/perf-baseline.mjs`, prod build on :4173)
| Condition | fps avg | p95 ms | worst ms | long tasks | profile |
|---|---|---|---|---|---|
| idle | 60.0 | 16.8 | 16.8 | 0 | CINEMATIC |
| speaking | 60.0 | 16.7 | 16.8 | 0 | CINEMATIC |
| hidden (3s) | 59.75 | 16.7 | 66.8 (visibility restore) | 0 | OPERATIONS→CINEMATIC recovery |

GPU0 (3060 Ti, render): 38% util avg, 7.65 GiB VRAM. GPU1 (3060): idle — no contention.

### Interaction & layout checks
- **Drawer geometry** (`_scratch_drawer_offset_verify.mjs`) at 1908×3182 and 1080×1920: single drawer, `drawerOverlapsNav=false`, GPU0+GPU1 content visible, same-tab click closes (0 drawers), tab switch keeps exactly 1 drawer. Screenshots: `artifacts/verify_drawer_above_nav_*.png`.
- **Layout fit** (`_scratch_verify_fixes2.mjs`) at all 5 target resolutions: **doc vertical overflow 0px everywhere**; rail tabs hidden in portrait (`[false,false]`), visible in landscape; chat dock 22% vh portrait / 23–25% landscape; all 6 OpsNav tabs toggle open→closed correctly with `aria-expanded`. (The 1366×768 "Vision Ops clipped" flag is the right rail's intentional internal `overflow-y-auto` scroll, not page overflow.)

### Screenshots (5 target resolutions, prod build)
Before/after pairs in `artifacts/`:
- `before-1228x2048.png` / `after-1228x2048.png` (portrait-desktop)
- `before-1440x2560.png` / `after-1440x2560.png` (portrait-large)
- `before-1920x1080.png` / `after-1920x1080.png` (landscape)
- `before-2048x1014.png` / `after-2048x1014.png` (wide-landscape)
- `before-1366x768.png` / `after-1366x768.png` (compact-landscape)

After-shots regenerated at HEAD (17:42–17:44) and visually verified: portrait shows the full 5-zone stack with rendered particle face (not blank), compact header, bounded chat, ops strip + footer; landscape 1920×1080 shows undistorted face, both rails fitting, chat bottom-center, no overlaps or cut-offs.

## 5. Constraints compliance

- ✅ Particle viz preserved (morph=1, jaw animation, profiles, degradation/recovery all re-verified)
- ✅ `faceData.ts` untouched · no static-image substitute · no invented telemetry
- ✅ No cloud dependencies · no model/GPU/XTTS/RVC/service changes
- ✅ Face not cropped/squashed (aspect-fitted camera) · approval counts + severity surfaced in nav badges
- ✅ Chat immediately accessible both orientations, bounded, persistent input, internal scroll
- ✅ No commits made without approval (see §6)

## 6. Pending approval

One **uncommitted** 1-line fix in the working tree: `src/components/Panels.tsx` — adds `key={g.name}` to the `HardwarePanel` GPU map (React missing-key console warning that failed the render-profile error gate; pre-existing, unrelated to the portrait redesign). Ready to commit as `fix(rocky-ui): add missing key to HardwarePanel GPU list` on approval.

~21 untracked `scripts/_scratch_*.mjs` diagnostic harnesses also remain uncommitted by design (verification tooling, not deliverable).