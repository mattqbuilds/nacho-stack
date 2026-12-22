# PROJECT.md

## What this project is

`nacho-stack` documents and operates the Nacho local-AI workstation: a Bazzite (Fedora Atomic) desktop with an AMD Ryzen 5 5600X, 64GB RAM, and dual RTX 3060/3060 Ti cards. It runs a private, local-only "JARVIS" assistant: a Strata-served Qwen4-35B-A3B Compact model as primary, Hermes Agent as the orchestration layer, Gemma 4 12B as the single fallback, and Piper for text-to-speech.

The repository is a private monorepo of reference docs, working scripts, configs, and daily logs. Docs and code live together so commits stay self-contained.

## Components

| Component | Role | Location / endpoint |
|---|---|---|
| Strata 0.2.37 | Inference engine and model management | `~/.local/bin/strata`, `~/.local/share/strata/` |
| Qwen4-35B-A3B Compact | Primary LLM | `http://127.0.0.1:8080/v1` |
| Hermes Agent 1.0.8 | Orchestration, tools, memory, compression | `~/.hermes/`, config `~/.hermes/config.yaml` |
| Gemma 4 12B QAT | Sole fallback LLM | llama.cpp, `llama-gemma.service`, same port 8080 |
| Piper 1.2.0 | Text-to-speech | `~/.local/share/piper/`, CLI/one-shot |
| faster-whisper (base) | Intended STT | Cache incomplete — not operational |
| Git / GitHub | Documentation and change tracking | `mattqbuilds/nacho-stack`, branch `main` |

## Data flow

1. User message → Hermes CLI/gateway → primary Qwen4 via Strata at `127.0.0.1:8080/v1`.
2. Hermes executes tools (terminal, files) and applies memory/compression/checkpointing.
3. If the primary is stopped or failing, Hermes falls back to the Gemma entry; the operator runs the failover procedure so Gemma starts only after Strata stops.
4. TTS requests use Piper locally; audio plays through the desktop audio stack.

## Hardware mapping

- GPU 0: RTX 3060 Ti 8GB — desktop/compositor, voice target.
- GPU 1: RTX 3060 12GB — primary LLM (Strata `--gpu 1`).
- The GPUs are separate; no unified VRAM assumption.

## Boundaries

- Local-only inference; no cloud LLM APIs.
- Private LAN only; no port forwarding or inbound exposure.
- No secrets in git.
- Explicit confirmation for physical-security or sensitive actions.

## Current state

See `TASK_STATE.md` for verified vs unverified, `VERIFICATION.md` for acceptance results, and `TODO.md` for remaining work.