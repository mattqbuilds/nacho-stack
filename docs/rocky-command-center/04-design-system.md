# 04 — Visual Design System

> Note: the Mission Control HUD reference image was not attached to the spec
> message (composer-pastes/images/Desktop/Pictures checked — none found).
> This system implements the written identity (futuristic mission control ×
> enterprise NOC × AI infra monitoring × cinematic sci-fi). Send the reference
> and I'll re-tune tokens to match before the prototype build.

## 1. Color tokens

```css
/* Surfaces */
--bg-0: #060B18;          /* deep navy — app background */
--bg-1: #0A1224;          /* panel background */
--bg-2: #0E1830;          /* raised panel / hover */
--bg-3: #13203C;          /* active / selected */
--line: #1C2B4A;          /* hairline borders */
--line-hot: #2A4166;      /* emphasized borders */

/* Accents */
--cyan: #22D3EE;          /* primary accent — interactive, data, focus */
--cyan-dim: #0E7490;      /* de-emphasized cyan */
--blue: #3B82F6;          /* secondary data series */

/* Status (semantic, never decorative) */
--ok: #34D399;            /* healthy */
--warn: #FBBF24;          /* warning / stale / pending approval */
--crit: #F87171;          /* critical / error / dead */
--mute: #64748B;          /* unavailable / unknown / disabled */

/* Text */
--text-0: #E6EEF9;        /* primary */
--text-1: #9FB0C9;        /* secondary */
--text-2: #5C6E8C;        /* tertiary / labels */

/* Sphere states (particle emission colors) */
--sp-idle: #22D3EE;  --sp-listening: #38BDF8;  --sp-thinking: #A78BFA;
--sp-speaking: #34D399;  --sp-tool: #FBBF24;  --sp-warning: #FB923C;
--sp-error: #F87171;
```

Rules: status colors appear ONLY as status (pips, badges, sphere state, alert
borders). Cyan = data/interaction. No purple/pink gradients outside sphere
"thinking" state. Contrast: text-0 on bg-1 ≥ 12:1; badges always carry icon +
text, never color alone.

## 2. Typography

- **Display/headers:** local-bundled condensed grotesque (e.g., bundled
  Archivo/Oswald subset) — uppercase, letterspaced 0.08em, panel titles 13px.
- **Body/UI:** system font stack fallback is acceptable but we bundle one
  variable font (Inter or similar subset, <120KB woff2) for consistency.
- **Data/mono:** bundled mono (JetBrains Mono subset) for ALL numbers, logs,
  JSON — tabular-nums, right-aligned columns.
- Scale: 11 / 12 / 13 / 16 / 20 / 28px. Big metrics (tok/s, progress %) use
  28px mono; labels 11px uppercase text-2.
- No external font CDNs — build-time bundling only (spec §12).

## 3. Spacing, shape, depth

- 4px base grid; panel padding 12–16px; gap 8/12px.
- Panels: 1px `--line` border, 6px radius (sharp, NOT pillowy), bg-1, subtle
  inner top highlight (1px `--line-hot` at 30% opacity) for the "console" feel.
- Corner ticks on key panels (mission, sphere frame) — 8px cyan L-brackets,
  the HUD signature.
- Depth via border + background steps only; no heavy drop shadows (NOC style).
- Critical alerts: 1px crit border + 24px scanline shimmer, max 1 Hz (motion-safe).

## 4. Data-viz language

- Live charts: uPlot (lightweight, canvas) — 60s rolling window, cyan line,
  grid `--line` at 40%, no area fill except context ring.
- Sparklines in GPU cards: 30px tall, mono-colored by health.
- Context ring: SVG arc, cyan fill = used, dim = remaining, label = tokens + %.
- Heat strip (bottom of hardware panel): 60 cells × last 5 min, green→amber→red.
- All charts: hover crosshair + value readout; Y axis auto-scale with min 0 for
  utilization; series labeled with freshness badge in legend.

## 5. Rocky sphere — state machine (spec §2: real states only)

| State | Trigger (real signal) | Visual behavior |
|---|---|---|
| idle | no active work, no live request | slow rotation (0.05 rad/s), cyan, low emission |
| listening | STT/voice-input signal present* | ripple bands from "equator", sky blue, rotation ×2 |
| thinking | Strata `live.state`=prefill/reading | particles converge inward, violet, pulse synced to prefill_tok_s |
| speaking | TTS synthesis/playback active + audio amplitude frames* | radial displacement = audio amplitude (real FFT), green, rotation ×1.5 |
| tool | tool execution event in flight | amber orbit ring, particles stream along ring path |
| warning | active warn-severity alert | orange flicker modulation at 2 Hz, motion-safe capped |
| error | active crit alert or gen error | red, particle scatter + shake ≤4px, 3s then decay to idle/warning |

Audio amplitude: backend pushes RMS frames (e.g., 30 Hz) ONLY while voice
pipeline reports active synthesis; sphere displacement maps RMS→radius. If no
amplitude source: speaking state falls back to state-colored pulse, labeled
"amplitude: unavailable" in tooltip — never random noise.

Particle budget: 20–25k points (GPU-friendly), InstancedMesh, adaptive quality
(halve if frame <50fps for 5s). `prefers-reduced-motion`: slow rotation + color only.

## 6. Badges & micro-copy

- Freshness badges (doc 01 §3): `MEASURED` (no badge, default), `DERIVED ƒ`,
  `ESTIMATED ~` (dashed underline), `HISTORICAL ⏱`, `STALE !` (amber),
  `UNAVAILABLE —` (mute, tooltip with reason).
- Every UNAVAILABLE tooltip states WHY (e.g., "per-proc VRAM requires admin
  nvidia-smi; not enabled").
- Empty states: "NO DATA — source not connected", never placeholder fake values.
- **Per-metric timestamp & source** (spec review 2026-12-11): every metric carries its own source label and last-update age from the doc 06 envelope — a panel-level badge is not sufficient. A GPU figure from 90 seconds ago must say so on the metric itself.
- Numbers: fixed-width mono, unit suffix small (tok/s, MiB, °C, W).
- Timestamps: relative age ("4s ago") live-updating; absolute on hover.

## 7. Iconography & motion

- Icons: bundled Lucide subset (stroke 1.5px), 14/16/20px.
- Motion: 150ms ease-out for hover/press; 300ms for panel state changes;
  no bounce; no auto-playing decorative loops except sphere (state-driven)
  and critical-alert shimmer (capped 1 Hz).
- Sound: none by default; optional UI click tied to Rocky TTS voice (off by default).