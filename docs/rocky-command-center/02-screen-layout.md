# 02 — Screen Layout (desktop-first 1920×1080)

## 1. Master grid

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ TOP BAR (48px): ROCKY COMMAND · gateway status · clock · search · settings   │
├────────────┬───────────────────────────────────────────┬─────────────────────┤
│ LEFT RAIL  │            CENTER STAGE                   │     RIGHT RAIL      │
│ (360px)    │            (~1160px)                     │     (360px)         │
│            │                                          │                     │
│ Mission    │   ┌───────────────────────────────────┐  │  LLM TELEMETRY      │
│ Control    │   │                                   │  │  · model/runtime    │
│ · objective│   │      ROCKY PARTICLE SPHERE       │  │  · tok/s live chart │
│ · stage    │   │      (Three.js, state-driven,    │  │  · TTFT, prompt tok │
│ · action   │   │       audio-amplitude reactive)  │  │  · context ring     │
│ · plan     │   │                                   │  │  · KV cache, queue  │
│   steps    │   └───────────────────────────────────┘  │  · errors, routing  │
│ · blocked  │                                          │                     │
│ · verify   │   STATE STRIP under sphere:             ├─────────────────────┤
│            │   idle/listening/thinking/speaking/     │  HARDWARE           │
├────────────┤   tool/warning/error + phase text       │  · GPU0 card        │
│ APPROVALS  │                                          │  · GPU1 card        │
│ (queue)    │                                          │  · per-proc VRAM*   │
│            │                                          │  · CPU/RAM/disk     │
│ VOICE      │                                          │  · PCIe, throttling │
│ · engines  ├───────────────────────────────────────────┤                     │
│ · voice id │  BOTTOM-LEFT: ACTIVITY STREAM (scrolling │  VOICE + VISION    │
│ · TTFA/RTF │  tool event log, click → inspector)      │  · audio viz        │
│ · queue    │                                          │  · screenshot card  │
│ · mic*     │                                          │  · OCR/observations │
├────────────┤                                          │  · history/stale    │
│ SERVICES   │                                          │                     │
│ · Strata   │                                          │                     │
│ · XTTS/RVC │                                          │                     │
│ · gateway  │                                          │                     │
│ · cron     │                                          │                     │
│ · healthwt │                                          │                     │
├────────────┴───────────────────────────────────────────┴─────────────────────┤
│ BOTTOM OPS BAR (56px, fixed): readiness · service pips · mission+progress% · │
│ phase · tok/s · model · approvals badge · warn/err counts · last-update age  │
└──────────────────────────────────────────────────────────────────────────────┘
```

`*` = no verified source on this machine yet → renders UNAVAILABLE with reason
(per-proc VRAM needs admin; mic state has no source). Never simulated.

## 2. Panel behaviors

| Panel | Interaction |
|---|---|
| Sphere | Drag = orbit, wheel = zoom, hover = state tooltip. Click = open Agent Ops overlay. State changes ONLY from real backend signals (SSE `agent.state`, `voice.state`, `llm.live`). |
| Mission steps | Click step → expand plan detail, deps, evidence, verification status. |
| Mission trace | Collapsible execution trace: objective → planning → tool execution → verification → completion, each with Complete/Active/Waiting status (spec review 2026-12-11). |
| Waveform | Live audio-amplitude waveform rendered beside the sphere, with a separate listening/thinking/speaking indicator. |
| Panels | Resizable rails and collapsible detail drawers instead of shrinking text; minimum font 11px (spec review). |
| Activity stream | Click event → inspector drawer (full record, doc 06 schema): args, result, duration, error, resources, verification. |
| Approvals | Approve / Reject / View-detail buttons; every decision written to audit + enforced backend-side. |
| GPU cards | Click → expand: per-process table, throttle reasons, PCIe link state, history sparkline. |
| Search (top bar) | Global: jump to panel, filter audit history, find tool events. |
| Bottom bar | Readiness pip click → service dependency map overlay (doc 03 §Services). |

## 3. Overlays (full-screen, ESC-closable)

1. **Event Inspector** — single tool-op record, all fields, copy-as-JSON.
2. **Audit History** — searchable, persistent, filterable (time/tool/result/severity), paginated from SQLite.
3. **Analytics** — historical trends: tok/s, TTFT, GPU util/temp/power, mission throughput (from rollups + Strata `history[]`).
4. **Service Dependency Map** — Strata → gateway → voice srvs → cron; edges light up on health changes.
5. **Failure & Recovery Center** — cron incidents, generation errors, voice restarts, retry/recovery state.
6. **Memory Inspector** — retrieved-context / conversation-cache visibility (Strata `conversation_cache` block is real: slots, evictions, disk on/off).
7. **Config & Version History** — gateway code_sha/version (from gateway_state.json), model identity, change log of adapter registry.
8. **Alert Center** — severity-managed notifications, ack/silence, history.

## 4. Responsive / LAN

- ≥1920: full layout above.
- 1440–1919: right rail narrows to 300px; hardware+voice panels stack; sphere min 480px.
- <1440 or LAN tablet: single-column mode — sphere + mission + bottom bar first; telemetry panels become tabs.
- LAN mode: read-only role (no approve/command buttons), token-gated, banner shows "LAN READ-ONLY".
- `prefers-reduced-motion`: sphere falls back to slow rotation + state color only.

## 5. Bottom ops bar contract (spec §9)

Left→right: **READY/DEGRADED/DOWN** (computed from service probes only — never
from mission state) · service pips (Strata, XTTS, RVC, Gateway, Cron, HealthWatch;
green/amber/red/grey-unavailable) · current mission title · **progress %** (from
kanban task completion — real data, independent of readiness) · execution phase
(Strata `live.phase`) · tok/s (live window) · active model · approvals pending
badge · warnings/errors counts (click → Alert Center) · last telemetry update age
("2s ago", turns amber >10s, red >30s).