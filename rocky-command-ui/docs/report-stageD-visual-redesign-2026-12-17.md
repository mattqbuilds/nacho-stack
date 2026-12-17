# Stage D Completion Report — Visual Redesign Implementation

**Date:** 2026-12-17
**Spec:** `docs/STAGE-C-VISUAL-SPEC.md` (approved via "finish all task")
**Scope:** Stage D implementation + Stage E chat-behavior verification + Stage G gates

## Changes

### `src/index.css`
- **Angular chassis (§4 geometry):** `hud-panel` border-radius replaced with
  `clip-path: polygon(...)` — 10px chamfers on TL + BR corners. Corner brackets
  and fasteners sit inside the cut; machine language preserved.
- **Panel variants (§4 differentiation):** `.hud-panel--cyan` (Mission Control,
  active/data), `.hud-panel--violet` (AI Core, neural), `.hud-panel--crit`
  (Approvals, existing), `.hud-panel--comms` (magenta voice-role edge light).
  Shared cyan power rail kept as system signature; hue shifts on borders/insets.
- **Typography scale (§3):** wordmark `.t-app` 17→20px; `.t-label` 12→11px
  (0.12em = 1.32px). Instrument readouts (`.t-stat-lg`/`.t-stat`) untouched
  (preserved list).

### `src/App.tsx`
- **Composition tuning (§6):** left rail 360→300px, right rail 380→320px,
  rail-tab offsets matched. Portrait unchanged (rails hidden).

### `src/components/Panels.tsx`
- LLM Telemetry: violet chassis + context gauge in recessed instrumentation well.
- Mission Control: cyan chassis; NEXT ACTION promoted to its own cyan well.
- Hardware: per-GPU bays emerald (healthy) / crimson (>75°C or throttled);
  Per-proc VRAM UNAVAILABLE hatched.
- Activity Stream: static verification state dots (emerald pass / crimson fail /
  amber pending).
- Approvals: pending-count well in caution amber under crimson frame.
- Vision Ops: "NO SOURCE CONNECTED" hatched placeholder (was mock-frame text).
- Voice Ops: mic UNAVAILABLE hatched.
- **Motion budget (§8):** ambient `pulse-soft` removed from kanban running badge
  and mission active step; state carried by glyph + color only. Remaining
  pulses are send/voice state indicators (ChatPanel, StatusRibbon) and the
  permitted crimson approvals shimmer.

### `src/components/ChatPanel.tsx`
- Comms dock chassis gets `hud-panel--comms` (magenta top-seam accent).

### `scripts/verify-typography.mjs`
- Label-tracking expectation updated to spec §3 scale (1.32px @ 11px).

## Verification (real-GPU env: msedge / d3d11 / RTX 3060 Ti + 3060)

| Gate | Result |
|---|---|
| Build (`tsc --noEmit && vite build`) | PASS |
| Render profile (verify-render-profile) | PASS — face preserved in Operations (morph 1.0, audio amp 0.8); manual switch; auto-trigger 60.5→7.5 fps → degrade → recover |
| Typography (5 resolutions) | ALL PASS — zero overflow, tracking 1.32/1.44/0.78px |
| Chat minimize/restore (Stage E) | PASS 23/23 — streaming under strip, VOICE LIVE latch, reload persistence, portrait clean |
| Busy-input lock | PASS 4/4 |
| Phase-D kanban (live backend) | PASS 11/11 — LIVE badge, 77=77 rollup, honest STALE degrade/recover, MOCK badging |
| E2E interaction (e2e-interaction.mjs) | PASS — all 5 states cycled (idle/listening/thinking/tool/speaking), peakMorph 1.0, ampMax 0.783 across 9 distinct levels, ttsHttp [200], 0 errors. The previously recorded Phase-B failure signature does NOT reproduce with XTTS :59720 warm. |
| Perf baseline — idle (preview :4173) | 60 fps avg, p95 59.5, worst 18.1ms, 0 long tasks, CINEMATIC stable, GPU0 util avg 33.4% |
| Perf baseline — speaking | 60 fps avg, p95 16.8ms, worst 16.9ms, 0 long tasks |
| Perf baseline — hidden | 59.6 fps avg, p95 16.8ms, worst 100ms (one-time visibility-restore spike, known class), 0 long tasks |
| Visual confirmation | PASS — portrait 1228x2048: face focal point, 5-zone stack, chamfered chassis, no clipping. Landscape 1920x1080: face dominant, 3 rails aligned, magenta comms edge, no overlaps (vision-verified via downscaled JPEGs). |
| After-shots | 5/5 resolutions captured, overflow=no at all (artifacts/stageD-*.png) |

Backends brought up for gates: rocky-ops :8420, XTTS :59720 (Strata :8080
already running). Environmental 500s from the dead proxy were confirmed as
backend-outage, not UI regression, before re-running the render gate.

## Protected constraints — verified intact
- Particle face: untouched rendering layer; no overlay crosses the silhouette;
  face owns contrast at rest (render-profile opsPreservation subtest).
- Freshness honesty: MEASURED/DERIVED/MOCK/UNAVAILABLE taxonomy unchanged;
  new hatched UNAVAILABLE treatments make absence *more* visible, never
  fabricate data.
- Local-only architecture, Strata/XTTS/RVC/rocky-ops connections, morph/audio
  pipeline, state machine: zero changes.

## Stage status
- **Stage D: COMPLETE** (this report)
- **Stage E: COMPLETE** (chat-min probe 23/23)
- **Stage F: COMPLETE** (landscape/portrait composition tuned + shot-verified)
- **Stage G: COMPLETE** (all build/render/typography/perf/E2E gates green)

Visual redesign (Stages C–G) is done. Remaining follow-ups are optional polish,
not gates: e.g. Voice Ops lamp styling depth, portrait ops-tab strip restyle.