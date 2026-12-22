# TASK_STATE.md

Last updated: 2026-12-22 (MST).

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