# TASK_STATE.md

Last updated: 2026-12-28/29 (MST) — Phase 5 live-state update added; the 2026-12-22 sections below remain historical.

## Phase 5 live-state update (2026-12-28/29)

- **Live `:8082` is a raw `llama.cpp` 1.2.0-dev Q4_K_XL container (`q4xl-8082`), not Strata.** Image digest `61cbaa7b…`, commit `6a72ead81`; 131,072 context; single slot; both GPUs split; 21,240 MiB expert/PLE weights in pinned CPU; 5,846 MiB MoE cache; `--moe-cache-cpu-share 0.00`; MTP n-max 2; q8_0 KV; FA on; 12 threads; `--cache-reuse` disabled.
- **Live log:** 240 tasks / 231 completed / 185 with ≥100 output tokens; median decode 21.68 tok/s (p90 34.14), median prefill 387.67 tok/s (p90 462.93), median MTP acceptance 0.75. Historical 16K: 702.00 prefill / 18.41 decode (31 tokens) / 26.606 s wall. Historical 9.3K: 624.10 / 26.50 / 16.55 s.
- **Strata 0.2.37** is installed but its runtime is **stopped**. `:8081` is exited (37 h); `:8080` is free. Agent Zero v2.16 (`2b0b3a4`) is running on `:5080`, not quadlet, with no boot auto-start. Hermes 1.1.1 (`4f19896848cf`) is on `:8742`, primary Q4_K_XL path, context 125,000, compression 0.75 / `threshold_tokens` 49,152 / target 0.20 / protect last 20 / min tail 3 / max attempts 3 / `checkpoint_required false` / `prepare_ahead true`.
- **New risks:** `hermes config get fallback_providers` returns `[]` and `llama-gemma.service` is inactive — there is currently no configured automatic fallback. The 125,000 context vs 49,152 compression threshold is an unresolved inconsistency. Boot persistence is missing for the Q4_K_XL container, Strata, and Agent Zero.
- **Phase 5 status:** research/documentation complete; **no production changes, no service restarts, no model/config edits**. Deliverables: `docs/jarvis/phase5/README.md`, `01-current-assessment.md`, `02-bottleneck-and-research.md`, `02b-research-and-comparison.md`, `03-target-roadmap-acceptance.md`, `BENCHMARK_MATRIX.md`, and `scripts/jarvis_phase5_bench.py` (dry-run/idle-guard tested; actual traffic requires `--confirm-traffic`).
- **Next:** approved maintenance window A/B (MoE cache CPU share, `-cmoe`/PLE offload, KV q4_0, split mode, threads, MTP n-max), then Strata-vs-Q4 task-quality A/B, then restore/configure fallback, resolve compression threshold, add boot persistence, STT/VAD push-to-talk, and a 24–72 h soak/rollback drill.

## Completion gates (A/B/C)

- **A. Production reliability:** resolve fallback, compression threshold, boot persistence, and recovery behavior. Open.
- **B. Jarvis implementation:** install/test specialist profiles, skills, delegation, memory, task execution, Agent Zero, computer use, and voice. Open.
- **C. Publication and soak:** acceptance tests, docs, rollback drill, 24–72 h soak, and verified GitHub publication. Open.

Phase 5 completes research/documentation, not the full mission. The experimental A/B belongs in an approved maintenance window and must not be mixed into ordinary production operation. Gate A must pass before Gate B claims a reliable Jarvis; Gate C only after a measured soak and a verified remote commit.

### Phase 6 — persistent controller (RUNNING / BLOCKED)

- One controller: `jarvis-mission.service` → `mission_supervisor.py` → `mission_controller.py`; observer is read-only.
- `COMPLETE` only when E2E delegation/task/computer use, compression, recovery, boot persistence, soak, acceptance, and docs publication all PASS. Missing reports are PENDING; stale/weak COMPLETE is corrected to BLOCKED.
- Current state: service active/enabled, supervisor PID 2598070, last controller PID 2599371, recovery PASS, boot PASS, `BLOCKED: BLOCKED`/`COMPLETE: PENDING`; missing E2E delegation/task/computer use, compression, soak. Not COMPLETE; no publication.
- Service restart/recovery verified (PIDs changed, state preserved, supervisor restarted controller). Boot units enabled/active; container start times unchanged.
- 2026-12-29: compression threshold fixed to 93,750/125,000 (backup `~/.hermes/config.yaml.20261229T070000Z.bak`); compression test runner waiting for idle slot, no PASS report. E2E Agent Zero endpoint blocked (`host.docker.internal`→169.254.1.2:8082 refused; live model 127.0.0.1:8082 via pasta), so `task_execution` remains BLOCKED; no E2E PASS. Controller remains `RUNNING`/`BLOCKED`; no publication.
- Live gateway restart UNVERIFIED: the Hermes gateway guard blocks restarting the gateway from inside its process tree; the controller loop is gateway-independent, but the live test must run from a separate shell. Host reboot not executed; boot enablement/linger/boot units are configured.
- Details: `docs/jarvis/phase6/PERSISTENT_CONTROLLER.md`.

## Goal

Upgrade the Bazzite workstation into a local JARVIS assistant: Strata-served Qwen4-35B-A3B Compact primary, Hermes Agent orchestration, Gemma 4 12B sole fallback, Piper voice, documented and committed to the existing GitHub repo.

## Current live state

| Item | State |
|---|---|
| Strata | 0.2.37 (build 0.1.89, Python 3.12.15) |
| Primary profile | `launch-jarvis-primary`, state `ready`, API identity verified |
| Primary model | `qwen4-35b-a3b-compact`, context 65,536, loaded |
| Primary endpoint | `http://127.0.0.1:8080/v1` |
| Primary VRAM | ~11,173 MiB on RTX 3060 (GPU 1); Ti at ~3,166 MiB desktop overhead |
| Gemma fallback | `llama-gemma.service`, model loaded on demand, ~6,264 MiB Ti + ~6,395 MiB 3060 while serving |
| Hermes | 1.0.8; primary Qwen4; one Gemma fallback entry; context 65,536 |
| Compression | Enabled; effective trigger 55,705 tokens; no verified automated commit in CLI-resumed sessions |
| Voice | Piper 1.2.0 + lessac medium verified (2.43 s audio, RTF 0.042, playback exit 0) |
| STT | Not operational (incomplete faster-whisper cache; no model weights) |
| VAD | No service installed |
| Hermes checkpoints | Filesystem snapshots before writes/edits/terminal; `checkpoint_required` false (needs external memory provider) |

## Configurations

- Hermes: `~/.hermes/config.yaml` — primary `qwen4-35b-a3b-compact`, base URL `http://127.0.0.1:8080/v1`, context 65,536, one Gemma fallback.
- Strata runtime: profile `launch-jarvis-primary`; engine flags `--context 65536 --kv int8 --gpu 1 --backend nvidia --access local --port 8080 --vision on --tune skip`.
- Gemma unit: `~/.config/systemd/user/llama-gemma.service`; serving context 65,536 (was 32,768).
- Gemma service config: `~/.config/llama.cpp/service.json`.
- Backups: `/var/home/nacho/backups/jarvis-2026-12-22/` — Hermes config/env, llama unit, service.json, plus 32K-specific copies.

## Verified

- Strata version and model identity via `/v1/models`.
- Qwen4 inference with thinking and `reasoning_effort` low/default; real content returned.
- Primary inference on the 3060 only (VRAM split observed).
- Hermes tool calls (terminal + file read) through the primary.
- Hermes automatic fallback to Gemma after the primary was stopped; `FALLBACK OK`.
- Gemma context raised; Hermes fallback succeeded afterward.
- Failover/restore: Strata stopped, Gemma served, Strata restored, Hermes primary again.
- Piper TTS end-to-end.

## Unverified / limitations

1. **Hermes automatic compression commits.** Compression is enabled and its 55,705-token trigger is known, but CLI-resumed sessions report `last real provider prompt 0`, so preflight defers. Probes produced `insufficient_messages` and `would_grow` aborts; no commit. A fresh 4-turn session showed the model condensing redundant blocks and recalling the marker/code, but that is model-level condensation, not a Hermes compressor commit.
2. **STT/VAD.** Not operational; pre-existing gap.
3. **Boot persistence.** The Strata runtime is managed via `strata runtime start --profile launch-jarvis-primary`; no boot unit has been added. After reboot, start it manually or add a unit (see TODO).
4. **Rollback live test.** Backups are validated in place; a full live rollback was not exercised to avoid unnecessary churn. Commands are documented.
5. **Voice GPU assignment.** No voice service is running, so the Ti's dedicated voice role is not demonstrated. Piper is CPU-based. The Ti is not allocated to primary inference.

## Files

- Plan/notes: `PLAN_JARVIS_STRATA.md` (untracked, pre-existing).
- Installer: `install.sh` (untracked, pre-existing).
- Backups: `backups/jarvis-2026-12-22/`.
- Docs: `README.md`, `docs/architecture.md`, `docs/jarvis/*`.