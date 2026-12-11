# Architecture

Last verified: 2026-12-11 (live checks: `nvidia-smi`, Strata config, Hermes config).

## GPU split (main workstation)

| GPU | VRAM | Role |
|---|---|---|
| RTX 3060 | 12GB | Primary inference card — Strata serves Qwen4-35B-A3B here |
| RTX 3060 Ti | 8GB | Secondary — Strata GPU offload uses both cards; Rocky TTS RVC server runs on GPU1 |

Total pool: 20GB VRAM. Strata config: `expert offload enabled (both GPUs)`, MTP on (6 drafts, ~85% acceptance), vision enabled (mmproj loaded).

## Ports & services (all localhost / private LAN)

| Port | Service | Notes |
|---|---|---|
| 8080 | Strata — qwen4-35b-a3b-ud-iq4_xs | Main LLM endpoint `http://127.0.0.1:8080/v1` |
| 18436 | Qwen3.5-9B | Secondary LLM |
| 18434 | TTS endpoint (Rocky/XTTS pipeline) | `http://127.0.0.1:18434/v1` |
| 59720 | Rocky XTTS server | Started via `rocky_say.py --server start` |
| 59721 | Rocky RVC server | Voice conversion, GPU1; ~1.4s warm / 6.5s cold |

## Model files (Strata, local disk — NOT in git)

`%LOCALAPPDATA%\Strata\Strata-data\models\qwen4-35b-a3b\`:
- `trunk40-UD-IQ4_XS.gguf` (~19.9GB) — trunk quant
- PLE shard `Qwen4-35B-A3B-UD-Q4_K_XL` (~11.5GB)
- `mmproj-BF16.gguf` (~902MB) — vision projector
- `expert-profile-40x256.bin`, `mtp-rt`

Launch config: `%LOCALAPPDATA%\Strata\launch\ud-iq4_xs-128k.json` — key flags: `--prefill 4096`, `--vram-reserve-mib 1984`, `--kv int8`, `--spec 2`, `--max-context 131072`, `--kv-resident 8192`.

## TTS stack (Rocky)

- venv: `C:\Users\sidur\rocky-tts\venv` (Python 3.10, torch 2.0.1+cu118, **numpy pinned 1.26.4** — numpy 2.x breaks torch/soundfile)
- `rocky_say.py --server|--rvc-server start|stop|status` manages both servers
- `rocky_cli.py` is server-first CLI; personality = MK-3 in `rocky_transform`
- Models: `hubert_base.pt` + `rmvpe.pt` in `assets/` (not in git)
- Separate from XTTS preset "Merida" (general TTS, Python 3.11 venv `tts-env-311`)

## Agent layer

- Hermes config: `%LOCALAPPDATA%\hermes\config.yaml` (HERMES_HOME — `~/.hermes` is stale)
- Context: 131072 tokens; compression threshold 80000 tokens, target_ratio 0.30, protect_last_n 8
- Cron jobs: `strata-health-watch` (hourly), `bug-scan-dispatch`/`bug-scan-report` (every 2h)
- SOUL.md (`~/.hermes/SOUL.md`): spoken-style TTS delivery instructions — template copy in `configs/SOUL-template.md`

## Network rules

- Private LAN only. No port forwarding, no inbound from internet.
- Frigate runs on a separate Ubuntu PC, independent of this stack.
- All inference endpoints bind localhost or LAN-internal.

## Unverified / open

- Live microphone transcription end-to-end (STT configured, not verified live)
- Frigate integration audit (planned, not started)