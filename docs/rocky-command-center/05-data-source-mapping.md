# 05 — Data Source & Telemetry Mapping

Every metric the spec asks for → the REAL source verified on this machine
(probed 2026-12-11). Freshness class per doc 01 §3.

## 1. LLM telemetry (spec §3) — Strata `http://127.0.0.1:8080/metrics` (JSON)

| Spec metric | Source field | Freshness |
|---|---|---|
| Active model & runtime | `engine.model`, `engine.version`, `hardware_static.gpu_name` | MEASURED |
| Prompt processing tok/s | `live.prefill_tok_s_mean`, `requests[].prompt_ms`+`prompt_read` | MEASURED |
| Generation tok/s | `live.tok_s`, `live.tok_s_mean`, `totals` decode_ms | MEASURED |
| Time to first token | `requests[].first_engine_token_s` | MEASURED |
| Prompt token count | `live.prompt_tokens`, `requests[].prompt_tokens` | MEASURED |
| Context usage / remaining | `live.prompt_tokens` ÷ `engine.max_context` (131072) | DERIVED |
| KV cache usage | `engine.kv` (int8), `engine.kv_resident`, `engine.arena_mib`, `conversation_cache` block | MEASURED |
| Model load/unload times | Strata launch logs / process start events (adapter) | ESTIMATED until proven |
| Inference queue depth | `live.queued` | MEASURED |
| Generation errors | `requests[].finish` ≠ `stop`, `reasoning_recoveries` | MEASURED |
| Model switching/routing | gateway `served_profiles`, `gateway_routing` table | MEASURED |
| MTP accept rate | `totals.drafts_offered` / `drafts_accepted` | DERIVED |
| Live charts / history | `history[]` (gpu_util, tok_s, prefill…) + own rollups | HISTORICAL |
| Conversation/memory cache | `conversation_cache`: slots, parked, evictions, disk_on/off | MEASURED |

## 2. Hardware telemetry (spec §4)

| Spec metric | Source | Freshness |
|---|---|---|
| GPU model/identity | `hardware_static.gpu_name`, nvidia-smi name | MEASURED |
| VRAM used/free/total | Strata `hardware.gpu_mem_used/total`, nvidia-smi memory.* | MEASURED |
| Per-process VRAM | nvidia-smi `--query-compute-apps` | **UNAVAILABLE** (shows `[N/A]`/`[Insufficient Permissions]` w/o admin) — badge + reason, never faked |
| GPU utilization | Strata `hardware.gpu_util`, nvidia-smi utilization.gpu | MEASURED |
| GPU temperature | Strata `hardware.gpu_temp`, nvidia-smi temperature.gpu | MEASURED |
| GPU power | Strata `hardware.gpu_power/power_limit`, nvidia-smi power.draw | MEASURED |
| Memory utilization (sys) | Strata `hardware.ram_used/total` | MEASURED |
| CPU / RAM | Strata `hardware.cpu`, `ram_used/total` | MEASURED |
| System temperatures | no `wmic`; MSAcpi adapter unproven | **UNAVAILABLE** until adapter verified |
| PCIe link state | Strata `hardware.gpu_pcie_gen/width` (+max), `gpu_pcie_rx_mb/tx_mb`, `gpu_pcie_bottleneck` | MEASURED |
| Thermal throttling | nvidia-smi `clocks_throttle_reasons.active` | MEASURED |
| Resource contention | Strata `hardware.gpu_util` vs load, disk_read/write_mb, derived contention score | DERIVED |

Both GPUs shown independently (GPU0 RTX 3060 12GB, GPU1 P104).

## 3. Voice operations (spec §5) — rocky-tts

| Spec metric | Source | Freshness |
|---|---|---|
| Active STT engine | config/adapter (Hermes voice) | adapter-dependent |
| Active TTS engine + voice | `:59720/health`→`{status,voice:rocky}`, `:59721/health`→`{voice:rocky-rvc}` | MEASURED |
| Time to first audio | wrapper timing event (TTFA) | MEASURED (once wrapper emits) |
| Synthesis duration | rocky_say/rocky_tts event | MEASURED |
| Real-time factor | synth_dur ÷ audio_dur | DERIVED |
| Audio duration | synth event | MEASURED |
| Sentence/chunk queue | rocky-tts queue state (adapter) | adapter-dependent |
| Playback status | voice pipeline event | adapter-dependent |
| Microphone state | no source | **UNAVAILABLE** |
| Interruption/cancellation | voice pipeline event | adapter-dependent |
| CPU/GPU alloc for voice | Strata hardware delta during synth window | DERIVED |
| Live audio viz | RMS frames while synth active (doc 04 §5) | MEASURED-when-active |

## 4. Vision operations (spec §6)

| Spec metric | Source | Freshness |
|---|---|---|
| Vision service/model | Hermes vision adapter / mmproj id | adapter-dependent |
| Latest screenshot + ts | screenshot artifact path + mtime | MEASURED (when capture adapter on) |
| Capture/inference latency | vision adapter timing | adapter-dependent |
| OCR / observations / elements | vision adapter output | adapter-dependent |
| Screenshot history | artifact dir listing | HISTORICAL |
| Stale-observation warning | observation age > threshold | DERIVED |

## 5. Agent operations (spec §7) — Hermes DBs (read-only)

| Spec metric | Source | Freshness |
|---|---|---|
| Current objective / stage / action | `gateway_state.active_work`, kanban `tasks` current | MEASURED |
| Plan & dependencies | kanban `task_links` | MEASURED |
| Completed / remaining steps | kanban `tasks` status counts | MEASURED |
| Next action / blocked | kanban task state | MEASURED |
| Retry & recovery state | `cron/executions.db` incidents, task_runs retries | MEASURED |
| Verification status | `state.db` `worker_receipts` | MEASURED |
| Evidence & uncertainty | receipts + messages (summary only, no CoT) | MEASURED |
| Mission progress % | completed ÷ total kanban tasks | DERIVED (independent of readiness) |

## 6. Activity / approvals / audit (spec §8)

| Spec item | Source |
|---|---|
| Tool event record (ts, tool, op, args, result, duration, error, resources, verification) | own `events` table (doc 06) fed by Hermes `messages`/`worker_executions` (ro) + adapter hooks |
| Human approval center | own `approvals` table, UI-enforced + backend-enforced |
| Searchable persistent audit | `events` + FTS5 index, paginated |

## 7. Bottom bar & services (spec §9)

| Item | Source |
|---|---|
| Service readiness | probe results only (Strata /health, XTTS /health, RVC /health, gateway_state, cron, health_watch) — never mission-derived |
| Service pips | per-service probe green/amber/red/grey |
| Mission + progress % | kanban (doc 05 §5) |
| Execution phase | Strata `live.phase` |
| tok/s / model | Strata live / engine |
| Pending approvals | approvals table count |
| Warnings/errors | alerts table counts |
| Last telemetry update | last SSE message age |

## 8. Coverage summary

- **MEASURED now (real, verified):** ~34 metrics (all LLM core, GPU/temp/power/PCIe/throttle, CPU/RAM/disk, voice engines+voice id, agent/mission via DBs, services, cache).
- **DERIVED:** context %, MTP accept %, RTF, contention, mission %, stale warnings.
- **UNAVAILABLE (honest, badged):** per-proc VRAM (admin), system CPU temp (adapter unproven), mic state.
- **Adapter-dependent (phase-gated):** vision full set, STT engine, chunk queue, playback, interruption, model load/unload timing.

Nothing is invented. UNAVAILABLE items render "—" with a reason tooltip and
never contribute to readiness or progress math.