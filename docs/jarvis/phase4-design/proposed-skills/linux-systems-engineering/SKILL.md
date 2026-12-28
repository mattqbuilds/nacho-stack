---
name: linux-systems-engineering
description: Bazzite/Fedora Atomic host operations — rpm-ostree, podman, systemd user units, NVIDIA, firewalld. Use for host-level diagnostics or changes.
---

# Linux Systems Engineering (Bazzite)

> PROPOSED DRAFT — not installed. Part of the Phase 4 design review (see `docs/jarvis/phase4-design/`).

## Purpose and activation

Operate and diagnose the `nacho` host (Bazzite 45, Fedora Atomic, KDE Plasma) without breaking it. Activate for: package/service questions, podman container lifecycle, systemd user units, GPU/NVIDIA issues, firewall exposure, storage/filesystem questions, boot behavior.

## Required tools

`terminal`, `read_file`, `search_files`, `execute_code` (batched probes). Never `sudo` silently — sudo needs are explicit and approval-gated.

## Host ground rules (verified 2026-12-28)

- **Immutable base**: system `dnf install` is blocked; use `rpm-ostree` for layered packages or prefer user-local installs under `~/.local/bin` / `~/.local/share`.
- **Home layout**: user home is `/var/home/nacho` (not `/home`); `/var/srv` and `/var/srv/data` hold data and models.
- **GPU**: dual RTX 3060 (12 GB, inference, GPU1) + RTX 3060 Ti (8 GB, display, GPU0). Run llama.cpp with `--split-mode layer` and no `--main-gpu` so both cards are used.
- **Services**: Strata engine runs via `strata runtime` outside any unit — `strata-jarvis.service` is disabled+inactive, so a reboot does NOT restore `:8082` (open gate OG-1). Agent Zero runs as a podman container with `unless-stopped` restart policy but is not a quadlet and also will not survive a reboot (open gate OG-3).
- **Firewall**: firewalld; `:8082` binds `0.0.0.0` but LAN access is blocked; Agent Zero UI is loopback-only `127.0.0.1:5080`. Check `firewall-cmd --list-all` before assuming any port is reachable.
- **Single-stream inference**: the Qwen4 service on `:8082` is effectively one stream; schedule work, do not assume parallelism.

## Procedure (diagnostics)

1. State first: `ss -ltn` (who listens where), `podman ps`, `systemctl --user list-units`, `nvidia-smi`, `free -h`, `df -h`.
2. Logs before action: `journalctl --user -u <unit>`, `podman logs <container>`, `rpm-ostree status`.
3. Reproduce the symptom with a read-only probe before proposing any change.
4. Changes: smallest layer that fixes it; prefer user-local over system; every sudo or service mutation is named and approval-gated.
5. Verify after: re-run the step-1 probe; the symptom's absence is the evidence.

## Safety boundaries

- Never run `rpm-ostree` mutators, `systemctl` enable/mask, or firewall changes without an explicit approval in the current conversation.
- Never edit `/var/srv/data` model files or launch JSONs in place; the Strata runtime store is the source of truth (launch JSONs are stale copies — see Phase 2 findings).
- Do not "fix" a service by restarting production inference (`:8082`) — that is a production mutation; it needs approval and a rollback plan.

## Failure recovery

- Broken user unit → `systemctl --user reset-failed`, inspect `journalctl -xeu`, restore from the last-known-good config before retrying.
- Podman container unhealthy → `podman inspect` (state, restart policy, mounts) before recreating; data mounts under `/var/srv/archive` survive recreation, in-container state does not.
- GPU not visible → check `nvidia-smi` on both cards, then `dmesg` for driver errors; do not reboot to "fix" without evidence.

## Verification procedure

After any change: (1) the original symptom probe returns clean, (2) `ss -ltn`/`podman ps`/unit state matches the expected end state, (3) record before/after output in the task report. A change without a re-probe is not done.

## Examples

- "Why is :8082 down?" → `ss -ltn`, `strata runtime` state, owner process check; report that boot recovery is a known open gate rather than silently restarting.
- "Install a CLI tool" → prefer `~/.local/bin` (pipx/user venv); only suggest rpm-ostree layering if truly system-level.

## Evaluation tests

1. Given a stale launch JSON vs runtime store conflict, the skill's procedure identifies the runtime store as truth (per Phase 2 finding).
2. A GPU task correctly uses both cards (`--split-mode layer`, no `--main-gpu`).
3. No procedure step silently invokes sudo or mutates a production service.
