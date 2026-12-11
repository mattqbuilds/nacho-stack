# 03 — Component Inventory

Every component lists: data binding (real source), states, and freshness badge source.

## Shell

| ID | Component | Data | States |
|---|---|---|---|
| S1 | TopBar | gateway_state.json (pid, state, code_sha, served_profiles), clock, global search | gateway running/stopped/restart-requested |
| S2 | BottomOpsBar | services probe results, kanban progress, Strata live.phase/tok_s, approvals count, alert counts, last SSE age | readiness 3-level; pips 4-color |
| S3 | OverlayHost | — | open/close stack, ESC handling |
| S4 | ToastStack | alert events | info/warn/crit, auto-dismiss per severity |

## Center stage

| ID | Component | Data | States |
|---|---|---|---|
| C1 | RockySphere (R3F) | SSE `agent.state`, `voice.state`, `llm.live`, audio amplitude frames | idle, listening*, thinking, speaking*, tool, warning, error (* = source-dependent; see 01 §3) |
| C2 | StateStrip | current state + Strata `live.phase` text | 7 states, color-mapped |
| C3 | ActivityStream | event envelope list (tool ops) | virtualized scroll; click→inspector |
| C4 | MissionTrace | mission steps w/ status | collapsible; complete/active/waiting per stage |
| C5 | Waveform | audio-amplitude history (real RMS frames when available) | live bars beside sphere; listening/thinking/speaking indicator |

## Left rail

| ID | Component | Data | States |
|---|---|---|---|
| L1 | MissionPanel | gateway `active_work`, kanban tasks/task_runs | objective/stage/action; plan steps done/remaining/blocked; retry state; verification badge |
| L2 | ApprovalQueue | approvals table | pending (pulsing amber) / approved / rejected / expired |
| L3 | VoicePanel | :59720+:59721 /health, wrapper timing events (TTFA, synth dur, RTF, audio dur), chunk queue, playback status | engines ok/dead; voice id; mic* UNAVAILABLE |
| L4 | ServiceList | probes: Strata /health, XTTS /health, RVC /health, gateway_state, cron jobs.json+executions.db, health_watch_state.json | ok/warn/dead/unavailable per service; last-check age |

## Right rail

| ID | Component | Data | States |
|---|---|---|---|
| R1 | LLMTelemetry | Strata /metrics: engine (model, version, context, kv, mtp), live (tok_s, prefill_tok_s_mean, prompt_tokens, queued, reused), requests[] (TTFT=first_engine_token_s, prompt_ms, decode_ms, finish), totals (drafts_offered/accepted → MTP accept %), conversation_cache | live chart 60s; context ring; queue depth; error list (finish≠stop) |
| R2 | HardwarePanel | Strata hardware block (GPU0 detail, PCIe rx/tx/bottleneck, cpu, ram, disk) + nvidia-smi (both GPUs, throttle reasons) | per-GPU card: model, VRAM used/free/total, util, temp, power; CPU/RAM; PCIe gen/width current vs max; throttle flags |
| R3 | PerProcVRAM | nvidia-smi --query-compute-apps | **partial**: shows `[N/A]`/`[Insufficient Permissions]` without admin → UNAVAILABLE badge + hint, never faked |
| R4 | VisionPanel | screenshot artifacts + OCR/observation events (adapter-dependent) | latest screenshot+timestamp, capture/inference latency, history, stale-warning if observation age > threshold |

## Overlays

| ID | Component | Data |
|---|---|---|
| O1 | EventInspector | one event record: ts, tool, operation, args, result, duration, error, resources, verification |
| O2 | AuditHistory | events table, FTS search, filters, pagination |
| O3 | Analytics | rollups + Strata history[]: tok/s, TTFT, GPU util/temp/power, mission throughput |
| O4 | DependencyMap | static graph + live health edges |
| O5 | FailureCenter | cron_incidents, generation errors, voice restarts (supervisor.log tags) |
| O6 | MemoryInspector | Strata conversation_cache: slots, parked, evictions, disk on/off, refused |
| O7 | ConfigHistory | gateway code_sha/version, model id, adapter registry versions |
| O8 | AlertCenter | alerts table: severity, ack, silence rules |

## Component count

17 rail/center components + 8 overlays + 4 shell = **29 components**.
Mock-data prototype (phase 2) implements all 29 with `MOCK` badges; real
bindings land phase-by-phase per doc 07.