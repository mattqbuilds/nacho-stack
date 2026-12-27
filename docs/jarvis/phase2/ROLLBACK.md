# PROJECT NACHO — ROLLBACK

**Updated:** 2026-12-27T01:35:55Z
**Principle:** reverse only what this project added or changed. Preserve Hermes, models, Samba, drivers, backups, and display settings. No destructive action without a backup and a tested path.

## Change inventory

| Change | Reversible? | Backup / source of truth |
|---|---|---|
| Strata `:8082` profile `host` 127.0.0.1 → 0.0.0.0 | Yes | `/var/srv/archive/ai/configs/strata/jarvis-qwen4-8082.json.pre-a0-20261226-180034` |
| Agent Zero container created/pulled | Yes — container only; data mount preserved | `/var/srv/archive/ai/a0/usr` |
| Agent Zero preset `api_base`/ctx patched | Yes | `/var/srv/archive/ai/a0/presets.yaml.bak-20261226-180500` and the container's `/a0/usr/plugins/_model_config/presets.yaml` |
| A0 CLI v2.17 installed | Yes — host tool | No production data; installer/uv tool |
| Voice model weights downloaded (Kokoro/Whisper) | Yes — cache only | Not critical; re-download if needed |
| Strata `:8082` started manually | Yes — stop profile | Runtime is not a persistent config change |

Hermes, Samba, drivers, models, monitors, and backups were not changed.

## Rollback: Agent Zero (container only)

Stop and remove the container, keeping the data mount:

```bash
podman stop agent-zero
podman rm agent-zero
```

This leaves `/var/srv/archive/ai/a0/usr` intact (data, chats, preset, memory). The UI/CLI delegation stops working; the primary Hermes path still uses Strata/Qwen4.

To remove the image too (only if you want a clean reinstall):

```bash
podman rmi docker.io/agent0ai/agent-zero:latest
```

Do not delete `/var/srv/archive/ai/a0/usr` unless you intend to lose Agent Zero data. If you need a full reset, copy it elsewhere first.

To restore the container:

```bash
podman run -d --name agent-zero --restart unless-stopped \
  -p 127.0.0.1:5080:80 \
  -v /var/srv/archive/ai/a0/usr:/a0/usr:Z \
  --add-host host.docker.internal:host-gateway \
  docker.io/agent0ai/agent-zero:latest
```

Then re-apply the preset if needed (see below) and verify `http://127.0.0.1:5080/`.

## Rollback: Agent Zero preset

The active preset is the source of truth inside the persistent mount:

```
/a0/usr/plugins/_model_config/presets.yaml
```

Host copy/backup:

```
/var/srv/archive/ai/a0/presets.yaml
/var/srv/archive/ai/a0/presets.yaml.bak-20261226-180500
```

Restore the backup:

```bash
cp -a /var/srv/archive/ai/a0/presets.yaml.bak-20261226-180500 \
  /var/srv/archive/ai/a0/presets.yaml
podman cp /var/srv/archive/ai/a0/presets.yaml \
  agent-zero:/a0/usr/plugins/_model_config/presets.yaml
podman restart agent-zero
```

Note: restoring the bundled preset returns Main/Utility to the bundled OpenRouter models. That is a cloud-path change, not a local fallback; only do it if you intend to use those presets. For local-only rollback, restore the previous local preset file instead.

## Rollback: Strata `:8082` bind/config

The profile backup is the pre-change config:

```
/var/srv/archive/ai/configs/strata/jarvis-qwen4-8082.json.pre-a0-20261226-180034
```

Restore and restart:

```bash
cp -a /var/srv/archive/ai/configs/strata/jarvis-qwen4-8082.json.pre-a0-20261226-180034 \
  ~/.local/state/strata/launch/jarvis-qwen4-8082.json
strata runtime stop --profile jarvis-qwen4-8082 --wait 60
strata runtime start --profile jarvis-qwen4-8082 --wait 600
```

Verify:

```bash
curl -sS http://127.0.0.1:8082/v1/models
ss -ltnp | grep 8082
```

Effect: Strata returns to `127.0.0.1:8082`; the Agent Zero container will lose its `host.docker.internal:8082` path until the bind is changed back to `0.0.0.0` or the container is configured otherwise. Hermes keeps working via loopback. Do this only when you intend to revert the container integration.

## Rollback: A0 CLI

Remove the host CLI (the Agent Zero container remains):

```bash
uv tool uninstall a0
# or remove /var/home/nacho/.local/bin/a0 if installed outside uv
```

Confirm `command -v a0` fails. This does not touch Agent Zero data or Strata.

## Rollback: voice assets

The Kokoro/Whisper weights are cache assets, not project data. To free space, remove the relevant Hugging Face cache entries inside the container or re-download later. Do not delete `/var/srv/archive/ai/a0/usr/workdir/voice-test.wav` unless you also remove the test evidence; it is a 145 KB artifact.

## What not to roll back / not do

- Do not reinstall Hermes over its data, delete models, or replace the working Hermes config.
- Do not stop Samba, Qwen4, or the Hermes gateway unless a specific rollback requires it and you have verified the impact.
- Do not change NVIDIA drivers/CUDA, reboot, or modify monitor settings as part of rollback.
- Do not remove existing backups under `/var/home/nacho/AI-STACK-BACKUPS/`, `/var/srv/media/model-backup/`, or `/var/srv/archive/ai/configs/`.
- Do not expose ports publicly to “fix” a local issue.

## Verification after rollback

```bash
curl -sS http://127.0.0.1:8082/v1/models        # Strata model/ctx
systemctl --user is-active hermes-gateway.service # gateway active
ss -ltnp | grep -E ':8080|:8082|:8742|:5080'      # expected listeners only
podman ps --format '{{.Names}} {{.Status}}'        # agent-zero state as intended
```

If Agent Zero was removed, `:5080` should be free; if it was restored, the UI should return 200. Hermes should remain active on `:8742`; Samba on `:445`; `:8080` should remain free unless you intentionally re-enable Gemma.

## Phase 2 — Rollback status

No production configuration was changed in Phase 2: no firewall rule, bind address, Samba setting, Strata profile, Hermes config, Agent Zero preset, or persistent audio setting was modified. Temporary test state was restored: the `phase2_test_sink` null sink was unloaded, Brave was moved back to PCI sink 57, Kate was closed, and F3/F4/computer-use were off with no A0 gateway running.

Backups: the existing Phase 1 backups remain authoritative (`.../jarvis-qwen4-8082.json.pre-a0-...`, `presets.yaml.bak-...`, model/HERMES backups). No new backup was required because no production config changed.

If the documented compression remediation is applied later: back up `~/.hermes/config.yaml`, make the pin/threshold/target/prune changes, restart the Hermes gateway in a maintenance window, verify 8082/8742 and a real long-context compression test, and roll back by restoring the backup and restarting the gateway. Do not apply it while the gateway is serving live messaging without that window.

Test artifacts (`evidence/phase2/*`, `/var/srv/archive/ai/a0/usr/workdir/phase2-*`, `/var/srv/archive/ai/a0-host/phase2-computer-use.txt`) are test data, not user/project data. Removing them is optional and should be limited to those named paths; do not delete memories, models, backups, or project history.

## Emergency note

If production inference or the gateway is broken and this project's changes are the suspect, stop at the last known-good backup, restore the Strata profile, and verify `/v1/models` before restarting anything else. The gateway-safety guard may prevent a direct gateway restart; use the documented status/restart path rather than killing the process blindly.