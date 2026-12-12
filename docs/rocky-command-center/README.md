# ROCKY Command Center — Design Package

**Status:** Design v1.0 — awaiting architecture approval
**Date:** 2026-12-11
**Target:** Local agentic-AI operations command center for Rocky (Hermes agent + Strata LLM + rocky-tts voice) on the main PC (Win11, RTX 3060 12GB GPU0 + P104 GPU1).

## Documents

| # | Document | Contents |
|---|----------|----------|
| 01 | [Information Architecture](01-information-architecture.md) | Domains, data flow, freshness model, security boundaries |
| 02 | [Screen Layout](02-screen-layout.md) | 1920×1080 grid, panel map, responsive/LAN behavior |
| 03 | [Component Inventory](03-component-inventory.md) | Every UI component with data binding and states |
| 04 | [Visual Design System](04-design-system.md) | Color, type, spacing, sphere state machine, badges |
| 05 | [Data Source Mapping](05-data-source-mapping.md) | Every metric → verified source → freshness class |
| 06 | [Backend Event Schema](06-backend-event-schema.md) | Event envelope, SQLite tables, SSE/REST contract |
| 07 | [Integration Plan](07-integration-plan.md) | Phases, acceptance tests, build order |
| 08 | [Telemetry Bridge Design](08-telemetry-bridge-design.md) | 2026-12-12 source re-verification, deltas, `rocky-ops` backend spec |

## Hard constraints (from spec §12, non-negotiable)

1. 100% local. No cloud, no CDN, no external fonts/telemetry. All assets bundled.
2. Bind `127.0.0.1` by default. LAN requires explicit flag + token auth.
3. No arbitrary shell execution exposed through the UI. Commands are a fixed, whitelisted adapter set; sensitive ones require approval.
4. Every displayed metric is tagged: `MEASURED` / `DERIVED` / `ESTIMATED` / `UNAVAILABLE` / `STALE` / `HISTORICAL`.
5. Never invent activity. A state with no real data source renders as UNAVAILABLE — it is never simulated. (Consequence: sphere "listening"/"speaking" states only fire on real signals; if a source is missing, that state simply never activates.)
6. Read-only access to Hermes/Strata state. The command center never modifies Hermes production config.
7. Mission progress is computed from real task data (kanban), independent of service readiness.

## Verified environment facts (probed 2026-12-11)

- Strata `http://127.0.0.1:8080/metrics` returns rich JSON: `engine`, `live`, `requests[12]`, `conversation_cache`, `totals`, `hardware`, `hardware_static`, `history[]`. `/health` and `/props` also live.
- rocky-tts: XTTS srv `:59720/health` → `{"status":"ok","voice":"rocky"}`; RVC srv `:59721/health` → `{"status":"ok","voice":"rocky-rvc"}`.
- Hermes: `gateway_state.json` (pid/state/active_work/served_profiles), `state.db` (sessions, messages, worker_executions, worker_receipts, gateway_routing, session_model_usage), `kanban.db` (tasks, task_events, task_runs), `cron/executions.db` (executions, cron_incidents), `telemetry/shared_metrics/metrics.sqlite3`.
- nvidia-smi: both GPUs queryable; `clocks_throttle_reasons.active` available; per-process VRAM = `[N/A]` / `[Insufficient Permissions]` **without admin** → labeled partial.
- No `wmic` on this box; CPU temp source unproven → UNAVAILABLE until an adapter proves it.
- Node v26.2.0 + npm 12.2.2 present; Python 3.14 present (backend runs in its own venv).