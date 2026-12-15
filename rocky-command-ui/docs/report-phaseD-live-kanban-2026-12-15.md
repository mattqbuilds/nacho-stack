# Rocky Command Center — Phase D: Live Hermes Kanban Integration

**Date:** 2026-12-15 · **Scope:** `rocky-command-ui` · **Status:** All gates green, uncommitted (spec forbade commit/push)

## 1. What shipped

Mission Control now consumes the real rocky-ops backend (`/api/snapshot` @ `127.0.0.1:8420`)
through a local Vite proxy and displays actual Hermes Kanban tasks with honest source-state
handling. No external network dependencies; no changes to rendering, audio, or agent state.

| File | Change |
|---|---|
| `vite.config.ts` | `/ops` → `http://127.0.0.1:8420` proxy (`/ops/api/snapshot` → `/api/snapshot`), shared `localProxy` config for dev + preview; `/llm`, `/tts` preserved |
| `src/types.ts` | `KanbanTask` (id, title, status, assignee, step, block_kind, created, completed + index signature), `KanbanRollup`, `KanbanSourceState` (`LIVE`\|`STALE`\|`UNAVAILABLE`) |
| `src/live/snapshot.ts` | **New.** Single 5s polling loop; `running`/`inFlight` guards (StrictMode-safe, no overlap); 4s AbortController timeout; structural validation before store update; failed poll never erases last snapshot |
| `src/store.ts` | Normalized kanban state + `applyKanbanSnapshot` / `markKanbanFailure`; reference-stable slices when content unchanged; fully separate from mock agent state |
| `src/components/Panels.tsx` | MissionPanel: live kanban section (rollup tiles, blocked-first prioritized list, show-all expander, last-error + last-update line) above existing mock mission, now explicitly badged **MOCK · PROTOTYPE** |
| `src/App.tsx` | `startSnapshotPolling()` / `stopSnapshotPolling()` lifecycle alongside mock feed |
| `scripts/probe-phaseD-kanban.mjs` | **New.** Reusable 11-check integration probe |

Untouched per spec: `faceData.ts`, particle geometry/shaders, facial morphing/jaw animation,
rendering profiles, XTTS/RVC config, Strata model config, GPU allocation, agent state machine.

## 2. Live backend data displayed (verified 2026-12-15)

- 43 tasks; rollup 40 done / 2–3 blocked / 0–1 running (counts shift between polls — the
  scanner cron adds tasks live; UI always reflects the most recent successful poll).
- Blocked rows: crit-red border + badge, `block_kind: not provided` — backend supplies
  `null`; shown honestly, never invented.
- Prioritization: blocked → running → done; only 5 done rows shown by default with a
  "show all 43 tasks" expander (no uncontrolled list).
- No completion percentages invented; rollup values used verbatim from the backend.

## 3. Source-state behavior (probe-verified, 11/11 PASS)

| State | Trigger | Behavior |
|---|---|---|
| LIVE | recent successful poll | green badge, "last update Ns ago" |
| STALE | last success exists, poll failed | badge degrades, snapshot preserved, last-error + stale age shown |
| UNAVAILABLE | never reachable | red badge, "No Hermes kanban snapshot yet", no LIVE label anywhere |
| MOCK | prototype mission section | always explicitly badged; never presented as live |

Recovery is automatic: next successful poll restores LIVE and clears the error.

## 4. Verification evidence

| Gate | Result |
|---|---|
| TypeScript (`tsc -p tsconfig.json`) | pass |
| Production build (`npm run build`) | pass (pre-existing >500 kB chunk warning only) |
| State-machine probe (`probe-state-machine.mjs`) | PASS — Phase C intact (8 states, waiting, approvals) |
| Render-profile gate (`verify-render-profile.mjs`) | PASS — face/jaw/pose unchanged |
| Perf baseline (idle, 8s) | 60 fps avg, p95 16.8 ms, p99 16.9 ms, 0 long frames — no regression |
| E2E (`e2e-interaction.mjs`) | Phase A pass; Phase B fails with **known pre-existing** amplitude failure (ampMax=0, ttsAllOk=false, headless TTS) — signature identical to pre-Phase-D, not concealed, not caused by this phase |
| Proxy end-to-end | `:5173/ops/api/snapshot` and `:4173/ops/api/snapshot` both 200, 43 tasks |
| Prod smoke (`smoke-prod-build.mjs`) | PASS |
| Integration probe (`probe-phaseD-kanban.mjs`) | 11/11 PASS (render, cadence 3 req/11s = single loop, failure→STALE w/ 8 rows preserved, recovery→LIVE, MOCK badge, no page errors) |
| UNAVAILABLE state | verified with route blocked before load: badge + no-snapshot message correct |
| Screenshots | 5 target resolutions captured (`artifacts/phaseD-live-*.png`), all `overflow=no`; 1920×1080, 1366×768, 2048×1014 visually inspected — LIVE badge, rollup tiles, red blocked rows, mock section all render cleanly |

## 5. Known limitations

- `block_kind` is `null` from the backend for blocked tasks → displays "not provided"
  until rocky-ops populates it.
- TopBar keeps its global "MOCK DATA — PHASE 1 PROTOTYPE" badge (app overall is still a
  prototype; the kanban panel carries its own honest source tag). Deliberate; flagged for
  Phase E decision.
- Portrait resolutions reach MissionPanel via the existing OpsNav MISSION tab (Phase C
  design, unchanged).

## 6. Git state

HEAD `9234e44` ("rocky-ops: kanban adapter + base adapter updates with tests").
Working tree: 5 modified files + `src/live/` + `scripts/probe-phaseD-kanban.mjs` untracked;
all pre-existing uncommitted work preserved. **Nothing committed or pushed** — Phase D spec
explicitly forbade it. Awaiting authorization if a commit is wanted.