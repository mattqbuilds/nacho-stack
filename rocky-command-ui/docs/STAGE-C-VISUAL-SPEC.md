# Rocky Command Center — Stage C Visual Design Specification

**Date:** 2026-12-17 · **Status:** PROPOSED — pending user approval (Stage C gate)
**Brief:** "Rocky Command Center — Complete Visual Redesign" (Armored Core × Blade Runner 2049 × Cyberpunk 2077 × Deus Ex MD)
**Companion wireframes:** `docs/STAGE-C-DESIGN-BOARD.html` (landscape + portrait compositions, token specimens)

---

## 1. Design intent & surface commitment

**Surface archetype: Monitor/Operate.** The user watches Rocky's state change (Monitor) while
taking action through approvals and the communications console (Operate). Density and
glanceability beat marketing framing. There is **no hero** — the particle face is the presence
focal point, and the shell is instrumentation arranged around it.

**Reference → Rocky language mapping** (principles, not copies):

| Reference | Principle adopted |
|---|---|
| Armored Core VI | Cockpit hierarchy: primary instrumentation around the focal subject; compact glanceable status; angular framing |
| BR 2049 (Territory) | Layered optical/holographic depth; fine technical markings; restrained visual noise; world-consistent technology |
| Cyberpunk 2077 | High-contrast information panels; technical typography; distinct alert colors; identity balanced with usability |
| Deus Ex: MD | Industrial system-control interfaces; layered functional panels; equipment status presentation; interaction-state design |

**Core objective (brief §2):** Rocky reads as a tactical AI operating system / neural command
terminal — intelligence, authority, precision, situational awareness, local/private ownership.
Not a website with neon borders.

**Non-negotiable (brief §3):** the particle face is a protected rendering layer. No orb, reticle,
ring, shell, overlay, or CSS layer crosses the facial silhouette. Scanning effects live outside a
protected exclusion region. The shell's brightest element is never the face's competitor — at rest,
the face owns the contrast budget. *(Stage B verified: orb + tactical reticle removed, full-head
framing confirmed at all 5 target resolutions.)*

---

## 2. Color system — semantic roles

Existing self-hosted tokens (`src/index.css` `@theme`) already align with the brief's roles.
Stage D assigns them **semantically and strictly** — color means something, everywhere:

| Role | Token | Hex | Usage rule |
|---|---|---|---|
| Active / targeting / data transmission | `--color-cyan` | `#00e5ff` | Primary system accent: active systems, selected tabs, data-flow pulses, focus rings |
| Healthy / ready / verified / connected | `--color-emerald` | `#00ff9f` | Service health OK, verified data, successful tool outcomes, connected backends |
| Neural processing / model activity / reasoning | `--color-violet` | `#7c4dff` | AI Core panel accent, inference/thinking state, model activity |
| Communications / voice / secondary systems | `--color-magenta` | `#ff2d95` | Voice Ops panel accent, comms console accent, speaking state |
| Waiting / caution / pending approval | `--color-warn` (amber) | `#ffb300` | Pending approvals, stale telemetry, caution states, queued work |
| Critical errors / dangerous actions | `--color-crit` (crimson) | `#ff2957` | Critical approvals, hard errors, dangerous-action confirmation |
| Structural surfaces | `--color-bg0..3`, `--color-line` | `#050508`→`#171b28`, `#2a3a5c` | Gunmetal/graphite/near-black deck surfaces, panel bodies, separators |
| Muted / secondary text | `--color-mute`, `--color-t2` | `#6b7a94`, `#a5b3c8` | Timestamps, units, secondary labels — never for alerts |

**Discipline rules (brief §4):**
- Do **not** make everything cyan. Cyan = active/data only. Health = emerald. Voice = magenta.
  Neural = violet. The palette is distributed across the shell, not concentrated on one hue.
- No indiscriminate neon glow. Bloom is reserved for: active approval emphasis, live transmission
  pulses, and the face's own emission. Resting panels carry edge light + depth only (existing
  `.hud-panel` hierarchy rule).
- Text never dark-on-dark: `t0 #f2faff` primary, `t1 #c9d6e6` secondary, `t2 #a5b3c8` tertiary.
- Sphere state colors stay authoritative for the face (`sp-idle/listening/thinking/speaking/tool/
  warning/error`); the shell echoes them only in status lamps and thin accent edges — the face
  remains the sole large emitter.

---

## 3. Typography roles

Existing self-hosted fonts only — **no external fonts, no cloud dependencies** (brief §9).

| Role | Family | Applied to | Treatment |
|---|---|---|---|
| Technical display | **Orbitron** (`--font-display`) | Wordmark, major system headings (panel titles, zone headers) | 600–700, `--tracking-title` 0.06em, never body-sized |
| Condensed UI | **Rajdhani** (`--font-ui`) | Labels, instrument names, nav, status text, buttons | 500–600, `--tracking-label` 0.12em for short labels only |
| Monospace telemetry | **JetBrains Mono** (`--font-mono`) | Live values, logs, tokens, telemetry, timestamps, chat body | 400–700; the "instrument readout" voice |
| Readable body | **Inter/system-ui** (`--font-sans`) | Messages, explanations, help text, long-form | 400–500, normal tracking |

**Hierarchy rules (brief §4):** do not make every element uppercase, tiny, or widely tracked.
Uppercase + 0.12em tracking is reserved for short instrument labels (≤3 words). Values and logs
are mono at readable sizes (≥12px). Titles use display face at panel scale only. Chat messages use
body/mono mix: user text in body face, tool/telemetry lines in mono.

**Scale (1080p baseline):** wordmark 20px · panel title 13px/0.06em · label 11px/0.12em ·
value 13–15px mono · body 13–14px · micro/meta 10–11px. Large-display zoom (≥2100px: 1.35,
≥3200px: 1.8) preserved as-is.

---

## 4. Geometry & panel archetypes

Replace generic rounded cards with armored, industrial, tactical geometry (brief §4):

- **Angular silhouettes:** chamfered/clipped corners via `clip-path` (e.g. 10px corner cuts on
  two opposite corners), never uniform border-radius. Existing `.hud-panel` bracket language
  (cyan TL/BL, magenta TR/BR L-marks) becomes the system-wide signature.
- **Segmented illuminated rails:** the existing top-rail power-segment strip (cyan segments with
  dark gaps) extends to every panel header — a single recognizable machine signature.
- **Inset instrumentation:** values sit in recessed "wells" (bg1 inside bg2 panel body, 1px
  inset line border) so telemetry reads as instruments, not text on cards.
- **Mechanical details, sparingly:** fastener dots (existing recipe), registration/alignment
  marks at zone seams, technical separators (1px `--color-line` with notch gaps).
- **Purposeful asymmetry:** rails differ in width and content density; panels are not a uniform
  grid of identical rectangles.

**Avoid (brief §4):** generic rounded dashboard cards · excessive pill labels · repeated identical
rectangles · large empty dark panels · decorative elements without operational purpose.

**Panel differentiation** — every subsystem is visually distinct (brief §5), sharing the armored
language but not the treatment:

| Subsystem | Accent | Distinctive treatment |
|---|---|---|
| Mission Control | cyan | Phase-progress ladder (segmented), kanban rows with block-kind markers, "NEXT ACTION" readout well |
| Approvals | crimson frame + amber pending | Big pending count, risk-tier rows (high=crit / med=warn / low=mute), unmistakable APPROVE/REJECT control pair |
| Activity · Tool Ops | cyan running / emerald ok / crimson fail / amber waiting | Chronological log stream, mono type, duration column, state dots (running = slow pulse) |
| AI Core | violet | tok/s + TTFT gauges, context-usage bar, inference-state lamp, backend latency readout |
| Hardware | neutral gunmetal + per-GPU emerald/crit | Split GPU 0 / GPU 1 instrument bays; VRAM/util/temp/power rows; stale/unavailable marked with hatch pattern, never fabricated |
| Voice Ops | magenta | TTS generation state, queue + latency when measured, speaking/listening lamps, active-voice readout |
| Vision Ops | emerald when live, hatched when not | Explicit "NO SOURCE CONNECTED" placeholder; never implies a camera is connected |

**Freshness honesty (brief §5/§9):** existing `FreshTag` (FRESH/MOCK/STALE) semantics preserved —
mock data stays visibly marked; no real data replaced with mock; unavailable telemetry identified
as such.

---

## 5. Communications console (chat)

Compact tactical communications console (brief §6), building on the Phase 3b collapse behavior:

- **Expanded:** conversation history + command input in a docked well below the stage; body face
  for messages, mono for tool/telemetry lines; streaming/thinking/tool/speaking indicators in the
  console header strip.
- **Minimized:** collapses to a narrow comms strip (magenta edge light = comms role) showing the
  latest-message preview + live state indicators; input draft and stream state preserved; TTS/LLM
  generation never interrupted by collapsing.
- **Face stage reclaims** the freed space (stage grows; camera framing proportions preserved).
- Preference persisted (localStorage); full focus + keyboard accessibility (existing Phase 3b
  behavior verified against brief in Stage E).

---

## 6. Landscape composition (proposed grid)

Deliberate composition — not one layout with CSS tweaks (brief §7).

```
┌────────────────────────────────────────────────────────────────┐
│ HEADER 48px — wordmark · mission phase · system status lamps    │
├──────────────┬────────────────────────────────┬────────────────┤
│ LEFT RAIL    │  CENTER STAGE                  │ RIGHT RAIL     │
│ ~300px       │  (flex, ≥46% width)            │ ~320px         │
│              │                                │                │
│ Mission      │   PARTICLE FACE                │ Activity       │
│ Control      │   protected presence layer     │ Tool Ops       │
│              │   brightest object on deck     │                │
│ Approvals    │                                │ AI Core        │
│ (pending     │                                │                │
│  count lamp) │                                │ Hardware       │
│              │                                │ Voice · Vision │
├──────────────┴────────────────────────────────┴────────────────┤
│ COMMS DOCK — collapsed strip 44px / expanded ~220px             │
└────────────────────────────────────────────────────────────────┘
```

- Face remains the central visual anchor; rails are organized side instrumentation (AC VI cockpit
  hierarchy).
- Comms console docks in the lower region; collapsed by default preference, never competing with
  the face.
- **No empty regions:** rails fill with purposeful instrumentation; stage is bounded by panel
  chrome (corner brackets at stage corners sit outside the face silhouette).
- Target: 1920×1080 primary; 2048×1014 wide and 1366×768 compact verified (Stage B).

## 7. Portrait composition (proposed stack)

Target: Dell S2725QS 1228×2048 (+ 1440×2560 verified Stage B).

```
┌──────────────────────────┐
│ HEADER (compact)         │  wordmark · status lamps · mission phase
├──────────────────────────┤
│                          │
│  FACE STAGE (capped)     │  largest practical unobstructed area;
│  head NEVER cropped      │  camera pans up when drawer opens (NN-6)
│                          │
├──────────────────────────┤
│ COMMS (collapsible)      │  bounded well / strip when minimized
├──────────────────────────┤
│ OPS TAB STRIP            │  MISSION · APPROVALS⚠ · ACTIVITY · HARDWARE · VOICE · VISION
├──────────────────────────┤
│ FOOTER                   │  compact status
└──────────────────────────┘
```

- Face gets the largest practical unobstructed area; **top of head never cropped** (brief §7).
- Critical status stays glanceable in header lamps + tab badges (pending approvals crit when
  high-risk, unacked alerts warn — existing behavior).
- Panels become compact instrument bays in a **drawer** (existing `holo-slab`, capped 45vh) opened
  from the tab strip; stage + chat stay mounted underneath (no canvas remount, no state loss).
- No page scrolling, no overlapping controls at target resolutions (existing overflow gate).

---

## 8. Motion & visual feedback

Purposeful, restrained motion only (brief §8):

| Motion | Where | Character |
|---|---|---|
| Instrument activation/deactivation | panel expand/collapse, drawer open | 120–180ms edge-light ramp |
| Data transmission pulse | comms strip on send/receive, tool-op stream | single traveling cyan pulse, never looping |
| State transitions | status lamps, approval risk change | color crossfade ≤200ms |
| Approval/alert emphasis | high-risk pending approval | slow 2s crimson edge breath — the only ambient pulse allowed |
| Controlled light response | hover/press on controls | existing bloom-on-hover rule; resting = no bloom |

**Avoid:** constant screen-wide flickering · excessive glitch · unnecessary spinning rings ·
large particle orbs · constant high-intensity bloom · animations that hurt readability or waste
GPU. `prefers-reduced-motion` disables all non-essential motion (existing CRT-veil handling
extended system-wide). Performance must hold under concurrent LLM + TTS workloads (Stage G gate).

---

## 9. Stage D change manifest

**Changes:** panel chrome refresh per §4 archetypes (chamfers, rails, wells, brackets); semantic
color assignment per §2 across shell; typography role enforcement per §3; subsystem differentiation
per §4 table; comms console restyle per §5; landscape/portrait composition tuning per §6–7.

**Preserved (brief §9):** face particle data, morph/animation pipeline, audio-reactive jaw, state
machine, local-only architecture, Strata/XTTS/RVC/rocky-ops connections, test + verification
scripts, all accepted fixes, real/mock data distinctions, model configs and GPU allocations.
No cloud services, external fonts, or CDN dependencies.

## 10. Acceptance mapping (brief §11 → design decisions)

| Criterion | How this spec satisfies it |
|---|---|
| Entire head visible at every resolution | Stage B verified 5/5; composition rules forbid stage cropping (§6–7) |
| No overlay obscures face | Protected presence layer (§1); Stage B removal verified; §8 forbids crossing effects |
| Face unmistakably main focal point | Brightest-object rule (§2), bloom reservation (§8), comms never competes (§5) |
| Cohesive armored sci-fi system, not generic website | Single geometry language (§4), world-consistent references (§1) |
| Consistent but differentiated panels | Shared chassis + per-subsystem accent/treatment table (§4) |
| Chat minimize/restore without state loss or voice interrupt | §5 (Phase 3b behavior, verified Stage E) |
| Deliberate landscape + portrait compositions | §6 and §7 are separate compositions, not CSS tweaks |
| Animation/audio tests pass, real/mock distinctions intact | §9 preserve list |
| Build/render/typography/overflow/E2E gates pass | Stage G (rocky-ui-verification skill gates) |
| GPU performance within baseline | §8 motion budget + Stage G perf gate |