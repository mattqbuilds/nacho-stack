# PROJECT NACHO — INSTALLATION

**Completed:** 2026-12-27
**Scope:** restore production inference, install Agent Zero under Podman, point it at the existing Qwen4 backend, install/connect the A0 CLI, and run acceptance tests.
**Rule followed:** no reinstall of Hermes, no model deletion, no driver changes, no reboot, no monitor changes, no second inference server, no Docker-over-Podman.

## 1. Pre-install audit (actual)

- OS: Bazzite NVIDIA Open, KDE Plasma; user `nacho`; Podman available and rootless; Docker not installed (`docker: command not found`).
- Containers before this work: `navidrome` (4533), `jellyfin` (8096, healthy).
- Ports before: `:8082` Strata was down; `:8080` free; `:8742` Hermes gateway active (PID 1860); `:8743` auxiliary.
- GPU 0: RTX 3060 Ti 8 GB with desktop/compositor (~2.2–2.5 GiB). GPU 1: RTX 3060 12 GiB idle (~63 MiB) before Strata restart.
- Hermes: v1.1.1 (2026.9.24), gateway active, model pinned to Qwen4.
- Strata profile `jarvis-qwen4-8082` existed with `host: 127.0.0.1`, port 8082, 131,072 ctx, GPU 1.
- Backups preserved under `/var/srv/archive/ai/configs/`, `/var/home/nacho/AI-STACK-BACKUPS/`, `/var/srv/media/model-backup/`.

**Decision:** restore `:8082` first (it was the outage), then install Agent Zero under Podman, then wire the preset and A0 CLI. No system packages or RPMs were replaced.

## 2. Restore Strata/Qwen4 on `:8082`

The profile was backed up before editing:

```
/var/srv/archive/ai/configs/strata/jarvis-qwen4-8082.json.pre-a0-20261226-180034
```

The only production config change was `"host": "127.0.0.1"` → `"0.0.0.0"` in:

```
~/.local/state/strata/launch/jarvis-qwen4-8082.json
```

Reason: the rootless Podman container reaches the host through `host.docker.internal` (169.254.1.2), while Strata listened only on loopback. After the change, `ss` showed `0.0.0.0:8082`; loopback still works for Hermes. This is a LAN-reachable bind, not internet-facing; see SECURITY.md.

Commands used:

```bash
strata runtime stop --profile jarvis-qwen4-8082 --wait 60
strata runtime start --profile jarvis-qwen4-8082 --wait 600
```

Verified:

- `/v1/models` returns `qwen4-35b-a3b-compact`, `max_context_length: 131072`, status `loaded`.
- GPU 1 uses ~11.1–11.2 GiB of 12 GiB.
- A chat completion returns `PROD_OK` with 94 total tokens (286 reasoning tokens at a 256-token cap).
- The Agent Zero container can reach `/v1/models` through `host.docker.internal:8082`.

**Rollback:** restore the backed-up profile and restart the profile. See ROLLBACK.md.

## 3. Install Agent Zero under Podman (not Docker)

Docker was not installed and was not installed over Podman. The official image was pulled and run with Podman:

```bash
podman pull docker.io/agent0ai/agent-zero:latest
podman run -d --name agent-zero --restart unless-stopped \
  -p 127.0.0.1:5080:80 \
  -v /var/srv/archive/ai/a0/usr:/a0/usr:Z \
  --add-host host.docker.internal:host-gateway \
  docker.io/agent0ai/agent-zero:latest
```

- Image digest: `59b1a995f5626cbb5805d74632ff22372752c759e98f88b2292aba7043f74a58` (created 2026-11-17).
- `/a0/usr` is bind-mounted from `/var/srv/archive/ai/a0/usr` (persistent data/config/conversations/workspace).
- `:Z` relabels the bind mount for SELinux; the first attempt without it failed with permission denied.
- UI: `http://127.0.0.1:5080/` (HTTP 200). The container also listens internally on 22 and 9000–9009, but only 5080 is published to the host.
- Restart policy: `unless-stopped`.

First-run dependencies: Agent Zero installed its Python runtime and initialized model presets. It reported version v2.16 (build 2026-11-17 14:28:13).

## 4. Point Agent Zero at the existing Qwen4 backend

The built-in Default preset had an empty `api_base`, so litellm sent requests to OpenAI and received 401. The persistent preset file was copied out, backed up, patched, and copied back:

```
/var/srv/archive/ai/a0/presets.yaml
/var/srv/archive/ai/a0/presets.yaml.bak-20261226-180500
```

Changes in the `Default` preset only:

```yaml
chat:
  provider: other
  name: qwen4-35b-a3b-compact
  api_base: 'http://host.docker.internal:8082/v1'
  ctx_length: 131072
utility:
  provider: other
  name: qwen4-35b-a3b-compact
  api_base: 'http://host.docker.internal:8082/v1'
  ctx_length: 131072
```

The file was copied to the container's `/a0/usr/plugins/_model_config/presets.yaml`, and the container was restarted. The UI's Main/Utility slots now display `Other OpenAI compatible / qwen4-35b-a3b-compact`. Efficiency/Power presets were left unchanged (they are not the active Default).

Verification: `a0 headless` returned `A0_OK`; delegation JSONL returned a final `DELEGATED_OK`; file/browser tests passed.

## 5. Install and connect the A0 CLI

Official host-side installer:

```bash
curl -LsSf https://cli.agent-zero.ai/install.sh | sh
```

Result: `a0` v2.17 in `/var/home/nacho/.local/bin/a0`.

Connection:

```bash
a0 --host http://127.0.0.1:5080
```

The interactive shell connected with host `/var/srv/archive/ai` and container `/a0/usr/workdir`. Defaults in the test session: `F3 Read&Write` off, `F4 Code-exec` off, computer use initially off, then enabled only for the controlled test and disabled afterward.

Non-interactive delegation used:

```bash
a0 --host http://127.0.0.1:5080 headless --new-chat \
    --output jsonl --print "<task>"
```

## 6. Voice assets used by the test

The container had Kokoro TTS and Whisper STT engines, but the voice plugins were not exposed as tools and the weights were not cached. The test invoked the engines directly:

- Kokoro v0.9.4 (`hexgrad/Kokoro-82M`, voice `af_heart`) — weights downloaded on first run.
- OpenAI Whisper CLI `base` (~139 MB) — weights downloaded on first run.

These are small local voice assets, not chat inference models. They were used only for Test G and do not alter the Qwen4 backend. The generated file is `/var/srv/archive/ai/a0/usr/workdir/voice-test.wav` (145,244 bytes, SHA-256 `f17f5c0adcdfbd9eb70bf2337a29032b0fcfb95e8630d53c657be702f75a067e`). If the container is recreated, these caches are in the container layer and may need re-downloading; they are not in the `/a0/usr` bind mount.

## 7. Persistence and boot

- Agent Zero: persistent `/a0/usr`, restart policy `unless-stopped`, container name `agent-zero`.
- A0 CLI: host binary; no service.
- Strata `:8082`: currently manual (`strata runtime start`); **not boot-enabled**. A systemd user unit can be created, but starting it while the live server is running would stop/restart the instance. This is a residual risk after reboot.
- No reboot was performed. No display settings were changed.

## 8. Acceptance summary

Tests A–F pass. Test G passes for file-based TTS/STT; live microphone/speaker is not wired. Test H passes with residual notes (Discord token invalid, 8082/8742 LAN bind, Strata not boot-enabled). See ACCEPTANCE.md for exact commands/results and ROLLBACK.md for undo steps.