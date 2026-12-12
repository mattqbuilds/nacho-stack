# 08 — Local Telemetry Bridge: Verified Design & Implementation Spec

**Status:** Design v1.0 — ready for architecture approval
**Date:** 2026-12-12 (all sources re-probed live on this date)
**Relates to:** doc 05 (data sources), doc 06 (event schema), doc 07 (integration plan). This doc does not replace them; it records the 2026-12-12 re-verification, the deltas found, and the concrete bridge implementation spec.

## 1. Purpose and integrity rule

The bridge (`rocky-ops` backend) is the **only** telemetry source the UI may
display. Rules inherited from doc 06 §6 and spec §12, non-negotiable:

1. Every value carries `source`, `ts`, and a `freshness` tag
   (`MEASURED / DERIVED / ESTIMATED / HISTORICAL / STALE / UNAVAILABLE`).
2. `UNAVAILABLE` requires a non-null `reason` and renders "—" — never a value.
3. A failing adapter degrades its subjects to STALE/UNAVAILABLE; it never
   crashes the backend and never fakes data.
4. Mission progress and service readiness are computed separately, never mixed.
5. All foreign sources are opened strictly read-only (`file:...?mode=ro` URI);
   the bridge writes only to its own `rocky-ops.sqlite3`.

## 2. Source verification (re-probed 2026-12-12)

| Source | Status | Evidence |
|---|---|---|
| Strata `:8080/metrics` | **VERIFIED** | 14.5 KB JSON: `engine` (model, max_context, kv, arena), `live` (state, queued, phase, prompt_tokens, tok_s, prefill_tok_s), `requests[]` (≤500; duration, finish, first_engine_token_s, decode_tok_s, drafts_offered/accepted, hit_rate), `conversation_cache`, `totals`, `hardware` + `hardware_static`, `history[]` (9 metric arrays × 60 samples) |
| Strata `:8080/health` | **VERIFIED** | JSON: status, max_context, model, loaded, service |
| XTTS `:59720/health` | **VERIFIED** | `{"status":"ok","voice":"rocky"}` (31 B, HTTP 200) |
| RVC `:59721/health` | **VERIFIED** | `{"status":"ok","voice":"rocky-rvc"}` (HTTP 200) |
| rocky `supervisor.log` | **VERIFIED** | Tagged events `[HEARTBEAT/READY/STARTUP/RESTART/CRASH/ERROR/PAUSE/GIVEUP]`; heartbeats (~5.5 min cadence) carry `rocky=up gateway=up strata=up` + listener PIDs. Census of last 2000 lines: 442 HEARTBEAT, 57 CRASH/RESTART (historical GPU-contention window), 1 GIVEUP. Stable since 00:48 restart (pid 15152) |
| `nvidia-smi` | **VERIFIED** | Per-GPU: utilization, memory.used/total, temperature, power.draw, throttle reasons. Cross-check role only — Strata `hardware`/`history` already covers GPU+system. Per-proc VRAM still **UNAVAILABLE** without admin |
| Hermes `gateway_state.json` | **VERIFIED** | pid, gateway_state, active_agents, session_store status, updated_at, code_sha |
| Hermes `state.db` (ro) | **VERIFIED** | 38 tables. `messages` 54,704 rows (tool_name, tool_calls, effect_disposition, timestamp, token_count, finish_reason) → tool-call audit; `sessions` 637; `session_model_usage` 900; `session_admissions` 1,428; `gateway_heartbeats` 18; `gateway_routing` 620. `worker_executions`/`worker_receipts` = **0 rows** (source exists, currently empty) |
| Hermes `kanban.db` (ro) | **VERIFIED** | `tasks` 12 (status, assignee, goal_mode, completion_contract, block_kind, current_step_key), `task_events` 338, `task_runs` 15 (status, outcome, error, last_heartbeat_at), `task_comments` 12. `task_links` = **0 rows** |
| Hermes `cron/executions.db` (ro) | **VERIFIED** | `executions` 199 (status, error, progress_at), `cron_incidents` 1 (failure_type, acked_at) |
| Hermes logs (tail) | **VERIFIED** | `agent.log`, `errors.log`, `gateway.log`, `gateway-stdio.log`, `desktop.log` — failure-visibility feed |
| `sessions/request_dump_*.json` | **VERIFIED** | Failure artifacts with `reason` field (e.g. `max_retries_exhausted`) |
| Hermes `telemetry/shared_metrics/metrics.sqlite3` | **DELTA — do not use** | Tables exist (`counter_aggregates`, `package_outbox`, consent tables) but data tables are **0 rows**. This is a consent-based usage-export pipeline, not an ops feed. Doc 05/README listed it; removed from the bridge source roster |
| Windows CPU temp | **UNAVAILABLE** | No `wmic`; MSAcpi adapter unproven |
| Microphone state | **UNAVAILABLE** | No source |

## 3. Bridge service spec (`rocky-ops`)

- **Location:** `C:\AI\nacho-stack\rocky-ops\` (new monorepo dir; frontend
  stays in `rocky-command-ui/`, frozen at `4d47541` until Phase 2 wires it).
- **Runtime:** own venv (`rocky-ops/.venv`, Python 3.14), FastAPI + uvicorn,
  pydantic v2 envelope models (doc 06 §1), aiosqlite (WAL), SSE via raw
  `StreamingResponse`. No CDN/cloud deps (spec §12.1).
- **Port:** `8420` — verified free 2026-12-12; outside reserved ranges
  (5357, 50000–50059). Binds `127.0.0.1` only; `--lan` + token auth is a
  later phase (doc 07 Phase 6).
- **Storage:** `rocky-ops/rocky-ops.sqlite3` (WAL), schema per doc 06 §2
  (events + FTS5, approvals, rollups, alerts, audit_log). Retention per doc 06.
- **Process:** single asyncio process; `rocky_ops.bat start|stop|status`
  following the existing rocky-tts service conventions (pythonw, no console
  window, pid file, logs under `rocky-ops/logs/`).
- **Launch hygiene:** started via absolute venv python path with a clean
  environment — never inherit the Hermes shell `PYTHONPATH` (known venv
  crash-triage pitfall).

## 4. Adapter roster and cadences (phase-mapped)

| Adapter | Source | Cadence | Phase | Emits |
|---|---|---|---|---|
| `strata_metrics` | GET /metrics | 1 s | 2 | LLM metrics, live state, hardware, history |
| `strata_health` | GET /health | 5 s | 2 | model load state, service readiness |
| `nvidia_smi` | subprocess query (CREATE_NO_WINDOW) | 5 s | 2 | GPU cross-check, throttle reasons |
| `voice_health` | XTTS + RVC /health | 5 s | 3 | engine/voice state |
| `voice_events` | tail supervisor.log | on-change | 3 | crash/restart/heartbeat events; crash-loop alert (monitors the OPEN XTTS GPU-contention issue) |
| `gateway_state` | read gateway_state.json | 5 s | 3 | gateway readiness, active agents |
| `hermes_logs` | tail errors.log / gateway-stdio.log | on-change | 3 | failure visibility |
| `health_watch` | nacho-eval health state | 60 s | 3 | existing cron health monitor integration |
| `kanban` | ro query | 10 s | 4 | mission progress, task runs, block states |
| `hermes_state` | ro query messages/sessions | 10 s | 4 | tool calls, session metrics, audit |
| `cron` | ro query executions/incidents | 30 s | 4 | scheduled-job health, incidents |
| `vision` / `stt` | phase-gated | — | 5 | UNAVAILABLE until an adapter is proven |

## 5. Data flow

```
sources (Strata, XTTS/RVC, supervisor.log, nvidia-smi,
         Hermes DBs/logs/gateway_state, kanban, cron)
  → adapters (pydantic-validated envelopes)
  → event bus (validate → persist → fan out)
  → rocky-ops.sqlite3 (events, rollups, alerts, audit_log)
  → SSE /api/stream  +  REST /api/snapshot, /api/events, /api/rollups
  → rocky-command-ui (sphere state machine driven only by real signals)
```

## 6. Bridge-specific acceptance tests (map to doc 07 T1–T12)

1. **Accuracy (T2/T3):** bridge values == Strata/nvidia-smi sample values at
   capture time; both GPUs reported independently.
2. **Read-only safety:** Hermes runs normally while bridge queries state.db /
   kanban.db / cron DBs (ro URI, short queries, no lock errors over 24 h).
3. **Degradation (T9):** kill Strata → subjects go STALE with reason; backend
   stays up; recovery re-emits MEASURED.
4. **No fabrication (T12):** audit query proves zero UNAVAILABLE subjects ever
   show a value or drive readiness/progress.
5. **Launch hygiene:** bridge venv starts clean under PYTHONPATH pollution;
   `rocky_ops.bat status` reflects reality.
6. **Soak (T10):** 24 h run — flat memory, bounded rollups, stable SSE.

## 7. UNAVAILABLE register (honest gaps)

- Per-process VRAM (needs admin) — badge + reason.
- System CPU temperature (adapter unproven) — badge + reason.
- Microphone state — no source.
- `worker_executions`/`worker_receipts` — source exists, 0 rows today;
  verification-status panel shows UNAVAILABLE until real rows appear.
- `task_links` — 0 rows today; dependency map empty until links exist.
- Vision/STT adapters — phase-gated (Phase 5).

## 8. Gate

This design is ready for **architecture approval**. On approval:

- **Phase 0:** scaffold `rocky-ops/` (venv, envelope schema → TS types,
  service bat, ro-URI DB access layer) — no UI changes.
- **Phase 1:** mock prototype in the existing UI per doc 07 (clearly labeled
  MOCK DATA) for visual sign-off.
- **Phase 2+:** real adapters per §4, only after sign-off.

Phase 7 (`4d47541`) remains frozen; `faceData.ts` and accepted evidence are
untouched by any of the above.