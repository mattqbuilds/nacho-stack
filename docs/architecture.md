# Architecture

> **Current-state correction (2026-12-28/29):** this file was last verified 2026-12-22 and describes the older Strata/8080/Piper topology. The live primary is raw `llama.cpp` 1.2.0-dev Q4_K_XL on `:8082` (131,072 configured, single slot, both GPUs split); Strata 0.2.37 is installed but stopped; `:8081` is exited; `:8080` is free. See `README.md` §Corrected live architecture and `docs/jarvis/phase5/03-target-roadmap-acceptance.md` §5.2 for the authoritative current architecture. This file is retained as the historical Phase 1/2 record.

## Current live architecture (2026-12-28/29)

| Layer | Current state |
|---|---|
| Entry / orchestration | Hermes Agent 1.1.1, gateway :8742; specialist profiles proposed/mapped; delegation default fail-closed |
| Executor | Agent Zero v2.16 `2b0b3a4`, :5080; scoped per-task access |
| Memory / durable state | Obsidian + FTS5/SQLite + task journal (planned/historical depending on status) |
| Inference | raw llama.cpp 1.2.0-dev Q4_K_XL container `q4xl-8082` on :8082; 131,072; single slot; both GPUs split; 21,240 MiB CPU expert/PLE; 5,846 MiB MoE cache; CPU share 0.00; MTP n-max 2; q8_0 KV |
| Fallback | none configured (`fallback_providers: []`; `llama-gemma.service` inactive) |
| Compression | Hermes 0.75 / `threshold_tokens` 49,152 / target 0.20 / protect 20 / min tail 3 / max attempts 3; 125,000 context inconsistency unresolved |

Last verified: 2026-12-22 (historical live checks: `nvidia-smi`, Strata `/v1/models`, Hermes logs, Piper CLI).

The previous Windows-era layout (Rocky XTTS/RVC, Qwen3.5-9B on 18436, `%LOCALAPPDATA%` paths) is historical and no longer describes this machine.

## GPU split (main workstation)

| GPU | VRAM | Role |
|---|---|---|
| RTX 3060 Ti (Strata GPU 0) | 8GB | Desktop/compositor; voice target when voice work runs |
| RTX 3060 (Strata GPU 1) | 12GB | Historical primary LLM inference — Strata `--gpu 1` |

The GPUs are not unified. Strata keeps the primary on the 3060 only; the Ti carries desktop overhead (~3GB observed) and is not part of primary inference. **Historical only.**

## Primary: Strata + Qwen4-35B-A3B Compact (historical)

> Historical 2026-12-22 record. The current primary is raw llama.cpp Q4_K_XL on :8082; this section is retained for the older install record.

- **Engine:** Strata 0.2.37 (build 0.1.89, Python 3.12.15), NVIDIA CUDA backend.
- **Model:** `qwen4-35b-a3b-compact` (HF `strata-engine/Qwen4-35B-A3B-Strata`, `Qwen4-35B-A3B-Compact-v3.strata`, 15.26 GB) with the required PLE Q4 lookup table (11.52 GB), optional MTP sidecar (375 MB), and vision projector (893 MB).
- **Profile:** `launch-jarvis-primary` — `--context 65536 --kv int8 --gpu 1 --backend nvidia --access local --port 8080 --vision on --tune skip --save-preset jarvis-primary`.
- **Endpoint:** `http://127.0.0.1:8080/v1` (OpenAI-compatible), `/health` returns `{"status":"ok"}`.
- **Runtime:** managed by Strata (`strata runtime start|stop --profile launch-jarvis-primary`). The engine holds ~11.2 GB on the 3060 when loaded.
- **Control plane:** `/var/home/nacho/.local/share/strata/Strata-data/`; model data under `models/qwen4-35b-a3b/`.

## Fallback: Gemma 4 12B via llama.cpp

- **Model:** `google/gemma-4-12B-it-qat-q4_0-gguf:Q4_0` (existing local files, unchanged).
- **Service:** user systemd unit `llama-gemma.service`, llama server on `127.0.0.1:8080`, `--split-mode layer` across both GPUs, q8_0 KV cache, flash attention.
- **Context:** changed from 32,768 to 65,536 so the 12B model meets Hermes' 64K compression minimum. The model's trained window is 262,144; this is a serving setting, not a model replacement.
- **Use:** only when the primary is stopped or failing. The failover procedure stops Strata first, then starts Gemma, so the two models never run simultaneously.

## Agent: Hermes Agent 1.0.8

- **Config:** `~/.hermes/config.yaml` (HERMES_HOME `~/.hermes`).
- **Primary:** `model.default = qwen4-35b-a3b-compact`, provider `custom`, base URL `http://127.0.0.1:8080/v1`, context 65,536.
- **Fallback:** one entry in `fallback_providers` — Gemma 4 12B, same local endpoint. It is the only fallback configured.
- **Compression:** enabled; threshold 0.5, target ratio 0.2, protect last 20 / first 3 messages. Effective trigger 55,705 tokens (85% of 64K).
- **Checkpoints:** Hermes creates filesystem checkpoints before writes/edits/terminal actions. `compression.checkpoint_required` is intentionally false because it requires an external checkpoint-capable memory provider.
- **Reasoning:** default effort medium; the endpoint accepts `reasoning_effort` low/high for task-appropriate routing.

## Ports & services (localhost only)

| Port | Service | Notes |
|---|---|---|
| 8080 | Strata (primary) or Gemma (fallback) | Exclusive backend; failover swaps them |
| — | Piper TTS | CLI/one-shot; `pw-play` for output |

No services listen on 59720/59721/18434/18436 on this machine.

## Voice

- Piper 1.2.0, `en_US-lessac-medium` (~63 MB), espeak-ng data, onnxruntime.
- TTS verified end-to-end: 2.43 s audio, RTF 0.042, `pw-play` exit 0.
- STT is **not** operational: the `faster-whisper-base` cache contains only ~2.7 MB (no model weights). No VAD service is installed. This was pre-existing.

## Failover & recovery

1. Stop Strata: `strata runtime stop --profile launch-jarvis-primary --if-owner-id <owner> --if-instance-id <instance> --wait 60`.
2. Start Gemma: `systemctl --user start llama-gemma.service`; wait for `127.0.0.1:8080`.
3. Hermes falls back automatically to the Gemma entry.
4. Restore: stop Gemma, start Strata, confirm `/v1/models` shows `qwen4-35b-a3b-compact` at 65,536 and Hermes logs the primary model.

See `docs/jarvis/FAILOVER.md` for the full procedure and measured VRAM.

## Network rules

- Private LAN only. No port forwarding, no inbound from internet.
- All inference endpoints bind localhost.
- No cloud LLM APIs.

## Unverified / open

- Hermes automatic compression commits in CLI-resumed sessions (usage not anchored; see `KNOWN_LIMITATIONS.md`).
- STT/VAD (pre-existing gap).
- Boot persistence for the Strata runtime (start manually or add a user unit).