# AGENTS.md — working rules for this repository

## Hard rules

- **No secrets.** Never commit `.env`, API keys, tokens, model weights, downloaded artifacts, caches, or runtime state. `.gitignore` blocks these; keep it that way.
- **Minimal, reversible config changes.** Back up every config file before editing. The Hermes config lives in `~/.hermes/config.yaml`; the llama service config in `~/.config/llama.cpp/service.json`; the unit in `~/.config/systemd/user/llama-gemma.service`. Backups are under `backups/jarvis-YYYY-MM-DD/`.
- **Do not touch GPU drivers, kernel settings, boot configuration, or Bazzite packages** without demonstrating necessity.
- **Do not run both LLMs on the 3060 simultaneously.** Controlled failover stops the primary before starting the fallback.
- **Do not treat the GPUs as one pool.** Strata `--gpu 1` is the RTX 3060 12GB. GPU 0 is the RTX 3060 Ti 8GB.
- **Do not overwrite existing model files.** Strata's official build is never replaced; custom builds need `--model-path`/`--custom-label`.
- **No cloud LLM dependencies.** Local-only inference and services.

## Current topology

- Primary: Strata 0.2.37, profile `launch-jarvis-primary`, model `qwen4-35b-a3b-compact`, 65,536 context, INT8 KV, MTP on, vision on, port 8080, Strata `--gpu 1` (RTX 3060 12GB).
- Fallback: Gemma 4 12B QAT via `llama-gemma.service`, same port 8080, 64K serving context, split across both GPUs, only while Strata is stopped.
- Agent: Hermes 1.0.8, primary Qwen4, one Gemma fallback entry.
- Voice: Piper 1.2.0 + `en_US-lessac-medium`. STT is not operational; no VAD service.

## Commands

```bash
# Strata primary
strata runtime status --profile launch-jarvis-primary --json
strata runtime start --profile launch-jarvis-primary --wait 600
strata runtime stop  --profile launch-jarvis-primary --if-owner-id <owner> --if-instance-id <instance> --wait 60

# Health
curl -sS http://127.0.0.1:8080/v1/models | jq '.data[0] | {id, context_length, status}'

# Gemma fallback
systemctl --user start|stop llama-gemma.service

# Hermes
hermes config get model
hermes config get fallback_providers
hermes chat -q '...' --oneshot --yolo -Q
```

## Change discipline

1. Audit before change: current config, processes, ports, VRAM.
2. Back up before edit.
3. Make the smallest change that satisfies the requirement.
4. Verify with live output; record measurements.
5. Commit only intended files; leave unrelated user changes untouched.
6. Never force-push or rewrite history.

If an operation could destroy data, replace a working service, or overwrite user changes, stop and ask.