# 07 — Integration Plan & Build Order

## Stack (per spec §11)

- **Frontend:** React + TypeScript, Vite, Tailwind CSS, shadcn/ui,
  React Three Fiber + three.js (sphere), uPlot (charts), Zustand (state),
  EventSource (SSE). All deps bundled locally; no CDN at runtime.
- **Backend:** Python FastAPI + uvicorn, asyncio adapters, pydantic (envelopes),
  aiosqlite (WAL), SSE via `sse-starlette` or raw StreamingResponse.
- **Persistence:** own SQLite (`rocky-ops.sqlite3`); foreign DBs read-only.
- **Process:** separate service, port 8420, own venv. Does not touch Hermes prod.

## Phases (incremental, each shippable + testable)

### Phase 0 — Scaffold & contract (this doc set = design approval gate)
- Repo layout: `rocky-ops/` (backend), `rocky-command-ui/` (frontend).
- Define pydantic envelope + TS types from doc 06 (single source: JSON schema → TS codegen).
- CI-free local dev: `backend/.venv`, `frontend/node_modules`.

### Phase 1 — Mock prototype (spec §13: "polished visual prototype, clearly labeled mock data")
- All 29 components (doc 03) rendered with a **mock adapter** emitting
  realistic-but-flagged envelopes (`source: "mock"`, banner "MOCK DATA" top-right).
- Sphere state machine fully wired to mock signals (proves state-driven animation).
- Layout, design system, badges, overlays (stubbed) — visual sign-off happens HERE.
- **No real telemetry yet.** Gate: user approves look/feel/IA.

### Phase 2 — Real LLM + hardware telemetry
- Adapters: `strata_metrics` (poll /metrics 1s), `nvidia_smi` (5s), rollups.
- Wire R1/R2/S2/R4(hardware part) to real envelopes; MOCK badges flip to real.
- Acceptance tests (below) T1–T4.

### Phase 3 — Voice + services + health watch
- Adapters: `voice_health`, `voice_timing`, `gateway_state`, `cron`, `health_watch`.
- Wire L3/L4/S2 pips, FailureCenter, DependencyMap. Sphere speaking/tool states live.
- Acceptance T5–T6.

### Phase 4 — Agent ops + audit + approvals
- Adapters: `kanban` (ro), `state.db` messages/worker_executions/receipts (ro).
- Wire L1 MissionPanel, ActivityStream, EventInspector, AuditHistory, ApprovalQueue.
- Approvals enforced backend-side + audit_log. Acceptance T7–T8.

### Phase 5 — Vision + memory inspector + analytics
- `vision` adapter (phase-gated on artifact availability), MemoryInspector,
  Analytics overlays from rollups + Strata history[]. Acceptance T9–T10.

### Phase 6 — Hardening, LAN, stability
- `--lan` + token auth + read-only role; CSP; retention jobs; long-run soak.
- Responsive/LAN layout pass. Acceptance T11–T12.

## Acceptance tests (spec §13)

| ID | Test | Method |
|---|---|---|
| T1 | Real-time update behavior | SSE latency <1.5s; reconnect resumes via Last-Event-ID; no gaps/dupes |
| T2 | Accurate GPU & VRAM reporting | backend values == nvidia-smi/Strata at sample time; both GPUs independent |
| T3 | Token throughput accuracy | tok_s matches Strata `live.tok_s`/`requests[]`; TTFT == first_engine_token_s |
| T4 | Mission progress accuracy | % == kanban completed÷total; changes only on real task state change |
| T5 | Voice telemetry | engines/voice id match /health; RTF == synth÷audio; TTFA from wrapper |
| T6 | Vision telemetry (phase 5) | screenshot ts == artifact mtime; stale warning fires on age threshold |
| T7 | Agent event integrity | every tool op has full §8 record; invalid envelope rejected+logged |
| T8 | Approval enforcement | high-risk cmd without approval → rejected+audited; with approval → runs |
| T9 | Error recovery | killing a source → STALE/UNAVAILABLE badge, backend stays up, recovers |
| T10 | Long-running stability | 24h soak: no leak, rollups bounded, SSE stable, memory flat |
| T11 | Responsive layouts | 1920/1440/<1440/LAN-read-only render correctly; sphere min size held |
| T12 | No fabricated data | audit: zero UNAVAILABLE subject ever shows a value or drives readiness |

## Deliverables (spec §13 final)

- Source (backend + frontend), `setup.md` (venv, npm, run, LAN+token),
  `docs/` (this package + API ref), test suite (pytest backend, vitest+playwright
  frontend), **integration-status report** mapping each spec metric → source →
  MEASURED/adapter-dependent/UNAVAILABLE at ship time.

## Risks & mitigations

| Risk | Mitigation |
|---|---|
| Per-proc VRAM / sys temp unavailable | Badge UNAVAILABLE + reason; never fake (T12) |
| Voice timing source not yet emitting | Phase-gate; sphere speaking falls back to state pulse, labeled |
| Strata /metrics schema drift | pydantic validation + adapter version pin; drift → STALE not crash |
| SSE flood from audio frames | separate audio stream endpoint; coalescing |
| Hermes DB lock contention | read-only URI + WAL; short queries; cache |
| HUD reference not supplied | design system tokenized; re-tune on receipt before Phase 1 |

## Build priority (stakeholder review 2026-12-11)

Within each phase, polish order is fixed:

1. Rocky sphere + overall visual identity
2. Real LLM token/latency telemetry
3. Independent GPU and VRAM monitoring
4. Mission execution and progress
5. Permanent bottom status bar
6. Event stream and verification
7. Voice and vision monitoring
8. Approvals, audit and recovery
9. Dependency map and historical analytics

Every metric ships with timestamp + source (doc 04 §6). Progress is calculated
from completed work, never from tokens generated.

## Approval gate

Phase 1 (mock prototype) starts ONLY after this design package is approved.
Real telemetry (Phase 2+) starts only after Phase 1 visual sign-off — per spec §13.