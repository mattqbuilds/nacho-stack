# PROJECT NACHO — CONFIGURATION

**Updated:** 2026-12-27T01:35:55Z
**Principle:** production configs preserved/ backed up; changes are explicit and reversible; secrets are `[REDACTED]`.

## Strata / Qwen4 on `:8082`

Profile: `~/.local/state/strata/launch/jarvis-qwen4-8082.json`

Effective production values:

| Key | Value |
|---|---|
| Model | `qwen4-35b-a3b-compact` (Qwen4-35B-A3B Compact pack) |
| Backend | Strata 0.2.37 / q4_lite 0.1.89 |
| Port / bind | `8082` / `0.0.0.0` (changed from `127.0.0.1` for container access) |
| Context | `131072` |
| KV | int8 |
| Spec / MTP | spec 2, MTP auto |
| Vision | enabled (mmproj + vision model) |
| GPU | 1 (RTX 3060 12 GiB) |
| Drafting | off |

Backup:

```
/var/srv/archive/ai/configs/strata/jarvis-qwen4-8082.json.pre-a0-20261226-180034
```

Start/stop:

```bash
strata runtime start --profile jarvis-qwen4-8082 --wait 600
strata runtime stop --profile jarvis-qwen4-8082 --wait 60
```

The runtime is currently manual and **not boot-enabled**. See RESIDUAL RISKS.

## Agent Zero container

Container name: `agent-zero`
Image: `docker.io/agent0ai/agent-zero:latest` digest `59b1a995f5626cbb5805d74632ff22372752c759e98f88b2292aba7043f74a58`
Restart: `unless-stopped`
Publish: `127.0.0.1:5080` → container `80/tcp`
Bind mount: `/var/srv/archive/ai/a0/usr` → `/a0/usr` (`:Z`, rprivate, RW)
Host alias: `host.docker.internal` → host gateway

Run shape (recreate with the same options; the data mount persists):

```bash
podman run -d --name agent-zero --restart unless-stopped \
  -p 127.0.0.1:5080:80 \
  -v /var/srv/archive/ai/a0/usr:/a0/usr:Z \
  --add-host host.docker.internal:host-gateway \
  docker.io/agent0ai/agent-zero:latest
```

## Agent Zero model presets

Persistent file: `/var/srv/archive/ai/a0/usr/plugins/_model_config/presets.yaml`
Host working copy/backup: `/var/srv/archive/ai/a0/presets.yaml` and `.bak-20261226-180500`

Active `Default` preset (chat/utility):

```yaml
- name: Default
  chat:
    provider: other
    name: qwen4-35b-a3b-compact
    api_base: 'http://host.docker.internal:8082/v1'
    ctx_length: 131072
    ctx_history: 0.7
    vision: true
  utility:
    provider: other
    name: qwen4-35b-a3b-compact
    api_base: 'http://host.docker.internal:8082/v1'
    ctx_length: 131072
```

Efficiency/Power presets remain the bundled OpenRouter entries and are not active. The provider `other` is Agent Zero's "Other OpenAI compatible" provider. The empty `api_base` was the cause of the 401; litellm defaulted to OpenAI.

To change a model/provider, edit the persistent preset file inside `/a0/usr` (or the host copy and `podman cp` it back), then restart the container. Back up first.

## A0 CLI

- Binary: `/var/home/nacho/.local/bin/a0`, version 2.17.
- Connect: `a0 --host http://127.0.0.1:5080`.
- Delegation: `a0 --host http://127.0.0.1:5080 headless --new-chat --output jsonl --print "<task>"`.
- Host toggles: `F3` file read/write, `F4` remote code execution, `/computer-use on|off`, `/browser host|container`.
- Test workspace: `/var/srv/archive/ai/a0-host`.
- Gateway probe ID used during testing: `nacho-a0` / `nacho-a0-test` (launcher gateway, scopes files/file_write/computer_use). The interactive TUI was used for the desktop test; the gateway is not left running as a permanent host-access service.
- Defaults in the tested session: F3 off, F4 off, computer use off after the test.

## Hermes

- Existing installation preserved; not reinstalled.
- Model: `qwen4-35b-a3b-compact` via the custom Strata endpoint on `:8082`.
- Gateway: `hermes-gateway.service`, active, PID 1860, listening `:8742`.
- Compression model: configured to Qwen4; it failed while `:8082` was down and recovered on the main model. With `:8082` restored, compression should use the local backend (separate acceptance still pending).
- Platform warning: Discord bot token invalid/revoked. This is a platform credential issue, not a gateway failure. Do not paste the token into docs; regenerate it in the Discord Developer Portal if needed.
- No Hermes config or data was changed by this project.

## Voice

- Engines: Kokoro v0.9.4 (`hexgrad/Kokoro-82M`, voice `af_heart`) and OpenAI Whisper CLI `base`, CPU.
- Test artifact: `/var/srv/archive/ai/a0/usr/workdir/voice-test.wav` — 145,244 bytes, PCM s16le 24 kHz mono, 3.025 s, SHA-256 `f17f5c0adcdfbd9eb70bf2337a29032b0fcfb95e8630d53c657be702f75a067e`.
- Transcript: `Jarvis voice test 123`.
- The voice plugins (`_kokoro_tts`, `_whisper_stt`) are present but not exposed as tools by default; the test invoked the CLIs directly. Live microphone/speaker audio is not wired.
- Weights were downloaded on first run to the container layer. They are not in `/a0/usr`; a container recreation may require re-download.

## Logs / artifacts

- Strata engine log: `~/.local/state/strata/launch/jarvis-qwen4-8082.engine.log`
- Strata restart log: `/var/srv/archive/ai/logs/strata-8082-restart.log`
- Agent Zero container logs: `podman logs agent-zero`
- Test outputs: `/tmp/a0-d.txt`, `/tmp/a0-e.txt`, `/tmp/a0-f.jsonl`, `/tmp/a0-voice.txt` (copy into the project evidence directory if retention is required)
- Computer-use test file: `/var/srv/archive/ai/a0-host/computer-use-test.txt` (29 bytes, SHA-256 `958c8f4a54da40ffce75a2af5d3508c1cb4977ee706f0f7ef35c58f8030b4062`)
- Agent Zero persistent data: `/var/srv/archive/ai/a0/usr`

## Phase 2 — Configuration findings / changes

**Hermes / compression (not changed).**
- `model.context_length: 125000`; provider `custom`, base URL `http://127.0.0.1:8082/v1`; the provider advertises 131072, and the pin wins.
- `compression`: enabled, `threshold: 0.75`, `threshold_tokens: 49152`, `target_ratio: 0.2`, `protect_last_n: 20`, `min_tail_user_messages: 3`, `max_attempts: 3`, `protect_first_n: 3`, `in_place: true`, `prepare_ahead: true`.
- `auxiliary.compression`: model `qwen4-35b-a3b-compact`, base URL `http://127.0.0.1:8082/v1`, provider custom. Direct check: `COMP_MODEL_OK`, 44 tokens.
- Automatic compression remains failing/blocked: logs show `prune:nothing_eligible`, `reclaim_below_minimum`, `tail_only`, and preflight progress of only ~1–3%; context reached 193K–231K in historical logs. The 125K pin is below the engine’s 131072. No config was changed; a safe remediation (backup, remove/raise the pin, review threshold/target/prune, disable Solar fallback for compression, gateway restart in a maintenance window, retest) is documented but not applied.
- Historical logs show compression-model connection/model-not-found errors and Solar Mini 4.5 Free fallback; the current direct compression check works, but the gateway must not fall back to Solar for compression.

**Audio (test state restored).**
- Default source: USB Wavo POD; default sink: USB analog stereo. The motherboard input has room noise only; the USB input is digital silence. No persistent audio config was changed.
- Test null sink `phase2_test_sink` was unloaded; Brave was moved back to PCI sink 57; no `parecord`/`paplay`/Kate/A0 gateway processes remain.

**Network (not changed).**
- Firewalld `FedoraWorkstation`/`enp7s0` allows only tcp/445 from `192.168.0.0/24`; 8082/8742/5080 have no LAN allow rules. No firewall/bind/Samba config was changed.
- 8080 remains free; no second inference server; Agent Zero reaches only 8082 via `host.docker.internal`.

**Test artifacts.** Phase 2 evidence is under `evidence/phase2/`; Agent Zero test files are under `/var/srv/archive/ai/a0/usr/workdir/` (delegation, multistep, live input/response) and `/var/srv/archive/ai/a0-host/phase2-computer-use.txt`. They are test artifacts, not user/project data; no project data was deleted.

## Changing / resetting

- Model preset: back up, edit, `podman cp` into `/a0/usr/plugins/_model_config/presets.yaml`, `podman restart agent-zero`.
- Strata bind/port: back up the profile, edit, stop/start the profile. Do not change while a dependent request is in flight.
- Agent Zero container: back up `/var/srv/archive/ai/a0/usr`; stop/remove only via ROLLBACK.md; the data mount is the source of truth.
- A0 CLI toggles are session-scoped; `/computer-use off` and `F4` off return to sandbox-only defaults.
- Do not edit Hermes config without a backup; this project did not.