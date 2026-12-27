# PROJECT NACHO — SECURITY

**Updated:** 2026-12-27T01:35:55Z
**Principle:** local-first, least privilege, explicit host access, no public internet exposure, secrets redacted.

## Exposure inventory (actual listeners)

| Port | Bind | Purpose | Exposure |
|---|---|---|---|
| 8082 | `0.0.0.0` | Strata/Qwen4 inference for Hermes and Agent Zero | Trusted LAN; required for the Podman container via `host.docker.internal`. Loopback also works for Hermes. No internet/port-forward known. |
| 8742 | `0.0.0.0` | Hermes messaging gateway | Trusted LAN; production gateway. Not changed. |
| 8743 | `127.0.0.1` | Hermes auxiliary/local service | Loopback only. |
| 5080 | `127.0.0.1` | Agent Zero UI/API | Loopback only. |
| 445 | `127.0.0.1` + `192.168.0.32` | Samba `media` share | LAN; expected for file sharing. |
| container 22, 9000–9009 | not published | Agent Zero internal services | Not reachable from the host except via the container network. |

No reverse proxy, router port-forward, or public DNS exposure was created. The gateway and Strata binds are LAN-wide because they are production services; changing them requires restarts and was outside the safe/no-break window. If “public” includes the LAN, restrict 8082/8742 with the host firewall and test Hermes/Agent Zero afterward; this is a documented residual risk, not a hidden exposure.

## Permission model

**Hermes**
- Existing tool permissions/config preserved. The project did not loosen Hermes permissions.
- Gateway remains the production entry; no public webhook/path changes were made.

**Agent Zero / A0 CLI**
- Agent Zero runs in a rootless Podman sandbox. `/a0/usr` is the persistent workspace; host filesystem is not mounted by default.
- `F3` host file read/write: **off** by default in the tested session.
- `F4` remote code execution: **off** by default; enabled only for the controlled Kate test, then disabled.
- `/computer-use on|off`: desktop control; enabled only for the controlled test, then disabled. The TUI reported “Computer use disabled for this CLI session (Allow).” Footer showed `F4 Code-exec OFF`.
- The launcher gateway probe used minimal scopes (`files`, `file_write`, `computer_use`) and was not left running as a permanent host-access service.
- Browser: container browser by default; `/browser host` is opt-in and grants control of a specific browser profile/remote debugging. Not enabled for the tested browser task (the container browser was used).
- Model preset uses the local Qwen4 endpoint; no cloud model is active for the Default preset.

**Prompt injection / untrusted content**
- Websites, documents, and model output can contain instructions. Agent Zero runs untrusted browser/file work in its sandbox; host tools are off by default.
- Do not grant F3/F4/computer use for a task based on a web page's instructions. Require explicit user approval and the narrowest scope.
- Logs should be reviewed when a host action is requested; the tested Kate action was user-specified and verified on disk.

## Data handling

- Local-first: inference, Agent Zero, and file work stay local by default.
- No private files were sent to external services for this build. The voice test downloaded small public model weights (Kokoro/Whisper) from Hugging Face; those are model assets, not private data.
- Optional/cloud services are disabled by default. The Discord gateway credential is invalid; it was not repaired or pasted into docs.
- Credentials/tokens are `[REDACTED]` in all records. Do not reproduce them.

## Audit / logs

- Agent Zero: `podman logs agent-zero`; persistent chats/preset under `/var/srv/archive/ai/a0/usr`.
- Strata: engine log `~/.local/state/strata/launch/jarvis-qwen4-8082.engine.log`; restart log `/var/srv/archive/ai/logs/strata-8082-restart.log`.
- Hermes: `journalctl --user -u hermes-gateway.service`; Hermes logs under `~/.hermes`.
- A0 CLI test outputs: `/tmp/a0-d.txt`, `/tmp/a0-e.txt`, `/tmp/a0-f.jsonl`, `/tmp/a0-voice.txt`; copy to the project evidence directory if retained.
- Test artifacts: `/var/srv/archive/ai/a0-host/computer-use-test.txt` (29 bytes), `/var/srv/archive/ai/a0/usr/workdir/voice-test.wav` (145,244 bytes).
- Logs may contain prompts/responses; treat them as sensitive and restrict access.

## Backups / recovery

- Strata profile backup: `/var/srv/archive/ai/configs/strata/jarvis-qwen4-8082.json.pre-a0-20261226-180034`.
- Agent Zero preset backup: `/var/srv/archive/ai/a0/presets.yaml.bak-20261226-180500`.
- Agent Zero data: `/var/srv/archive/ai/a0/usr` (persistent bind mount).
- Hermes/model backups: existing `/var/home/nacho/AI-STACK-BACKUPS/`, `/var/srv/media/model-backup/`, and archive configs. Untouched.
- See ROLLBACK.md for exact stop/restore steps.

## Residual risks / recommended hardening

1. **LAN-wide 8082/8742 binds.** Functional for the container/gateway, but reachable by other LAN devices. If the threat model includes LAN peers, add firewall rules allowing only localhost/the Podman gateway for 8082 and localhost for 8742, then retest. Do not apply blindly; it can break the container or gateway.
2. **Strata `:8082` not boot-enabled.** After a reboot, inference may be down until the profile is started. Create/enable a user unit only when the server is not live, or use a watchdog that respects the manual state.
3. **Live voice not wired.** File-based TTS/STT works; microphone/speaker audio is not routed into/out of the container. The container has no audio device/socket in this setup. A host audio bridge or host-side voice pipeline is the next step; do not claim live voice until tested.
4. **Agent Zero voice plugins not exposed as tools.** The test used the CLIs directly. For a first-class voice tool, enable/expose the plugins and verify permissions; do not assume the plugins are active.
5. **Container recreation loses non-bind-mounted caches** (Kokoro/Whisper weights, some runtime caches). `/a0/usr` and the preset file persist; model caches may need re-download. Persist the cache if offline/voice reliability matters.
6. **Discord token invalid.** The gateway is running, but that platform integration is not authenticated. Regenerate the token if Discord use is required; do not reuse an old secret.
7. **Agent Zero host access toggles are powerful.** F3/F4/computer use can read/write files and control the desktop. Always turn them off after a task; the tested session is now off.

## Phase 2 — Network security audit (actual)

Actual listeners and effective exposure:

| Port | Bind | Firewalld FedoraWorkstation/enp7s0 | Effective exposure |
|---|---|---|---|
| 8082 | `0.0.0.0` | no allow rule | Loopback + Podman container via `host.docker.internal`; LAN blocked by firewalld |
| 8742 | `0.0.0.0` | no allow rule | Loopback + local gateway; LAN blocked by firewalld |
| 8743 | `127.0.0.1` | n/a | Loopback only |
| 5080 | `127.0.0.1` | n/a | Loopback only |
| 445 | `127.0.0.1` + `192.168.0.32` | allow tcp/445 from `192.168.0.0/24` | LAN by design for Samba; loopback too |
| 8080 | no listener | n/a | Free |

Firewalld is active on `enp7s0` in the `FedoraWorkstation` zone with `target: default`; its only allow rule is tcp/445 from `192.168.0.0/24`. The `0.0.0.0` binds on 8082/8742 are not the effective LAN exposure; the firewall is. The container (pasta) reaches 8082 through `host.docker.internal` (HTTP 200) but not 8742/8743/5080/445 (connection failures), so Agent Zero has the Strata access it needs and no broader host access.

Samba: anonymous login and share listing succeed; the `media` share returns `NT_STATUS_ACCESS_DENIED` for anonymous access; SMB1 is disabled. The 445 LAN allow is deliberate for the media share. No Samba config was changed.

Phase 2 changes/cleanup: no firewall, bind, Samba, Strata, Hermes, or Agent Zero production config was changed. Temporary test audio (null sink) was unloaded; Brave was moved back to the PCI sink; no Kate/A0 gateway/parecord/paplay processes remain; 8080 is free. The prior Phase 1 Strata `0.0.0.0:8082` bind remains, backed up and documented.

Residual risks:
- If firewalld is stopped, reloaded without the zone, or a new zone/interface is added, the 8082/8742 `0.0.0.0` binds could become LAN-reachable. Keep the default zone rule and re-run this audit after firewall changes.
- The Samba anonymous listing is exposed; data access is denied. If guest listing is not required, restrict it.
- The 125K Hermes context pin, failing compression, and silent microphone are separate availability/verification risks, not LAN exposure.

## What was not changed

- Hermes installation, data, model binding, gateway process, and Samba configuration were not replaced or broken.
- No NVIDIA driver/CUDA changes, no reboot, no monitor/display changes, no model deletions.
- No public port forwards or firewall openings were created.
- No credentials were written into the project docs.