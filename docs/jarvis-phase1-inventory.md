# Jarvis Phase 1 — Capability Inventory (Read-Only Audit)

**Date:** 2026-12-28 (MST) · **Method:** read-only live-host inspection · **Production impact:** none

Scope: inventory of the live `nacho` host per project brief §3. No installs, no config edits, no service changes, no benchmark requests. `:8082` was queried read-only; `/proc/<pid>/cmdline` was read for process-state comparison. Sources: `ps`, `ss`, `systemctl`, `podman`, `firewall-cmd`, `nvidia-smi`, `lscpu`, Hermes CLI (`status`, `--help`), live config files, and `/var/srv/data/ai/` evidence directories.

## 0. Ground-truth snapshot

| Item | State (verified 2026-12-28) |
|---|---|
| OS | Bazzite 45.20261221 (Kinoite), kernel 7.3.9-ogc1.1.fc45.x86_64 |
| CPU | AMD Ryzen 5 5600X, 6 cores / 12 threads |
| RAM | 62 GiB total; 18 GiB used; 43 GiB available; 15 GiB swap (6.2 GiB used) |
| Disk | /var/home 929 GB; 290 GB used; 638 GB free (32%) |
| GPU 0 | RTX 3060 Ti 8 GB — display; 2,419 MiB used |
| GPU 1 | RTX 3060 12 GB — inference; 11,140 MiB used; ~1.1 GiB free (no room for a second 35B engine) |
| Hermes | v1.1.1 (2026.9.24) stable, local `4f19896848cf`, git install at `~/.hermes/hermes-agent`; gateway running; platform Housemate; 1 cron job active |
| Strata | terminal 0.1.89 + q4_lite engine `0.1.89-linux-x86_64-cuda-cuda13` |
| Production | `:8082` — `serve.server` PID 19206 (binds `0.0.0.0`) + `strata` engine PID 19241; model `qwen4-35b-a3b-compact`, ctx 131,072; `strata-vision` PID 19226 (multimodal active) |
| Containers | navidrome (up 26 h), jellyfin (up 26 h, healthy), agent-zero (up 25 h); qwen4-8081 (exited — stale) |
| Docker | not installed (rootless Podman only) |
| cron daemon | absent (Bazzite); automation = systemd user timers + Hermes cron |
| Firewall | FedoraWorkstation zone on `enp7s0`; services: `dhcpv6-client` only; one rich rule: 445/tcp accept from 192.168.0.0/24. No other inbound allowed |

**Effective engine flags** (from `/proc/19241/cmdline` — ground truth):
`--spec 3 --spec-long-ctx 3072 --lookup-max-t 12 --kv int8 --kv-grow --prefill 4096 --expert-cache auto --ple-io direct --ple-gguf …/Qwen4-35B-A3B-PLE-Q4.gguf --expert-profile …/profile.bin --vision --max-context 131072 --conversation-cache-mib 13056`

## 1. Inventory

### 1.1 Installed and verified

- **Hermes Agent 1.1.1** — gateway running; on-demand delegation (`delegate_task`) working in active use (spawn ledger present); Advanced Delegation plugin installed (`~/.hermes/plugins/advanced-delegation`, model-routing skill loaded); 1 script-only cron job (repo main-commit check, every 120 min, last run ok); checkpoints available (`--checkpoints`); `hermes pause`/`resume` emergency stop present.
- **Skill library** — 1,048 skills installed (989 uncategorized + curated categories). Progressive disclosure already active; library sprawl noted, not broken.
- **Memory** — persistent MEMORY/USER stores; `state.db` (SQLite with FTS), `sessions/`, `projects.db`, `SOUL.md`, `memory-wiki` plugin. Session search available.
- **MCP** — `honcho` connected (44 tools). 57 hosted connectors enabled but **not authorized** (none needed by the mission; leave alone).
- **Browser automation** — browser toolset working; Brave running as a flatpak app service; `hermes-browser-extension` plugin installed under `~/.hermes/plugins/`.
- **Computer use** — `cua-driver` 0.82.1 installed (`~/.hermes/tools/`, on PATH); `computer_use` plugin present; `at-spi-dbus-bus` (accessibility) running; Wayland confirmed (`--ozone-platform=wayland` in the Hermes desktop process). Driver installed but not yet exercised on this host (see 1.2).
- **Agent Zero** — podman container `agent-zero` (`docker.io/agent0ai/agent-zero:latest`), running since 2026-12-26 18:05 MST; web UI bound to `127.0.0.1:5080` (loopback only — good isolation posture); config at `~/.agent-zero`. This supersedes the GIT_STATUS §9 record "Agent Zero is not installed."
- **OpenJarvis hygiene lane** — `/var/srv/data/ai/openjarvis/`: `archive-stale.sh`, `compaction_guard.py`, `probe.py`, `config.toml`, `env.sh`; weekly `openjarvis-archive.timer` (Persistent, 1 h randomized delay; never fired yet). The compaction guard is a hygiene fallback, not a fix.
- **Bench evidence** — `/var/srv/data/ai/models/bench-results-8082-20261227-090700/` present (`summary.json`, `requests.jsonl`, `audit-server-evidence.txt`, `summary-by-size.txt`, `summary.txt`) plus 4 earlier bench dirs; harness `/var/srv/data/ai/models/bench-qwen4-8082.py` present.
- **Verification harness + rollback plan** — `scripts/strata_baseline_verify.py` + `docs/strata-mtp-ab-rollback.md` published (`9f95c39`); dry-run green against the §1 baseline.
- **Obsidian vault** — `~/Desktop/Mariner` present (knowledge-specialist anchor).
- **nacho-stack repo** — `main` synced with `origin/main` at audit time.
- **Network exposure** — verified: `:8082`, `:8096`, `:5080` are not reachable from the LAN under the current firewall configuration.

### 1.2 Installed but unverified

- **Agent Zero version "2.16"** (brief claim): image is `:latest`; OCI labels show the Kali-base build (created 2026-02-01, revision `bc19fe13`) but no Agent Zero version field. Version **unverified**. Isolation/permission model **untested** — loopback-only web confirmed, but job bounds, resource caps, and exec permissions have not been exercised.
- **Voice chain**: `faster-whisper-base` model cached (`~/.cache/huggingface/hub/models--Systran--faster-whisper-base`); `kokoro-tts` plugin in catalog (`plugin-catalog/kokoro-tts.yaml`); `audio_cache/` + Hermes AudioService process present. End-to-end physical-mic → STT → Hermes → TTS → speaker **untested**; no `whisper`/`whisper.cpp`/`kokoro`/`piper` binaries on PATH.
- **cua-driver**: installed, never exercised on this host.
- **honcho MCP**: connected; depth of use unverified.

### 1.3 Missing and recommended (Phase 2/3 candidates)

- **Named Hermes profiles** — `~/.hermes/profiles/` does **not exist**. Required for Phase 3 specialist isolation. Create only with approval; production config untouched.
- **hermes-agent-self-evolution** (NousResearch, MIT, DSPy+GEPA) — not installed; repo existence verified 2026-12-28. Phase 8 candidate; install only into an isolated dev profile.
- **Local Kokoro TTS install** — catalog entry only; not installed.
- **Compression fix / long-session reliability work** — recorded Failing/Unresolved (published rollback doc §6); no fix installed.
- **Shadow engine lane** — infeasible on this host (GPU1 ~1.1 GiB free vs ~11 GiB needed for a second 35B instance); requires an approved maintenance window or a different host.

### 1.4 Broken or incomplete

- **Hermes auto-compression: Failing; long-session reliability: Unresolved** (recorded, tracked, not fixed).
- **Config drift — launch JSONs vs runtime:** all three launch JSONs (`jarvis-primary.json`, `jarvis-qwen4-131k.json`, `jarvis-qwen4-8082.json`) say `"qwen4_mtp_spec": 2`; the effective engine cmdline is `--spec 3 --spec-long-ctx 3072 --lookup-max-t 12`. Runtime `/proc` cmdline is ground truth (per the A/B rollback doc). The JSONs are stale — do **not** "repair" them to match without approval.
- **`strata-jarvis.service`: `disabled` + `inactive`** while the engine runs (PID 19241). The engine was not started through this unit; **after a reboot, `:8082` will not come back automatically**. Re-enabling is a config change → approval gate. (Prior assistant memory said "enabled, linger on" — stale; corrected.)
- **`hermes_otel_live.db`** — legacy 1.x store, not read by 2.0, and it **can hold prompts and responses**; cleanup requires stopping Hermes → approval gate (`otel.py old-store --delete`). Also `content_capture=full` on the OTel local store (privacy consideration).
- **qwen4-8081 container** — exited ~10 h ago (stale llama.cpp experiment lane). Recommend archive, not removal, pending approval.
- **`:8082` binds `0.0.0.0`** — currently firewall-blocked from the LAN, but the all-interfaces bind is a latent exposure if firewall configuration changes. Flagged; not changed (constraint).
- **Stale assistant-side memory notes** (corrected this session): "Port 8080 is jarvis-primary" (8080 no longer listens; production is `:8082` via `jarvis-qwen4-8082.json`) and "Host is Fedora 45 Atomic" (actually Bazzite 45).

### 1.5 Not recommended

- **QEngine on this hardware** — tuned for 24 GB cards with a 46 GB DenseINT8 checkpoint; this host lacks cmake/ninja; 8–16 GB cards are documented as "slower." Wrong hardware class; experimental lane only if 24 GB hardware ever appears.
- **Docker install** — absent by design (brief constraint); rootless Podman covers the need.
- **Bulk connector authorization** — 57 hosted connectors enabled but unauthorized; none required by the mission. Leave alone.
- **Installing all optional plugins at once** — brief §11 forbids; staged adoption only.
- **Starting `:8080`/`:8081` or any second inference server** — brief constraint; no GPU1 headroom anyway.
- **cron daemon install** — Bazzite ships no cron by design; systemd timers + Hermes cron cover automation.

## 2. Live config vs process state (comparison)

| Config artifact | Says | Process reality | Verdict |
|---|---|---|---|
| `launch/jarvis-qwen4-8082.json` | `qwen4_mtp_spec: 2` | `--spec 3 --spec-long-ctx 3072 --lookup-max-t 12` (PID 19241) | Drift — runtime is truth |
| `launch/jarvis-primary.json`, `jarvis-qwen4-131k.json` | `qwen4_mtp_spec: 2` | Not running (no `:8080`/`:8081` listeners) | Stale siblings — keep for rollback references |
| `strata-jarvis.service` | enabled + active (prior record) | `disabled` + `inactive`, engine alive anyway | Broken auto-start assumption — see 1.4 |
| Firewall | blocks all inbound except the 445 rich rule | `:8082` on `0.0.0.0`, `:8096` (pasta/jellyfin) on `*` | Compliant now; latent bind risk flagged |
| Agent Zero web | — | `127.0.0.1:5080` only | Compliant (loopback) |

Duplicates/stale found: 4 older bench-results dirs (evidence — keep); 2 `config.yaml` backups + `state.db` pre-update backup (intact — do not overwrite); `jarvis-primary.*` + `jarvis-qwen4-131k.*` launch configs (superseded — keep, the rollback doc references them).

## 3. What already works (Phase 2/3 should build on these)

On-demand delegation (`delegate_task` + spawn ledger), script-only cron, gateway/Housemate, skill progressive disclosure, session search + FTS state store, persistent memory, browser automation, computer-use driver (installed), Agent Zero container (running, loopback), Obsidian vault, OpenJarvis compaction guard (hygiene fallback), and the published verification harness + MTP A/B rollback plan.

## 4. Gaps Phase 2 must resolve

1. No named profiles → specialist isolation (Phase 3) has no home yet.
2. Compression Failing + long-session Unresolved → the brief's durable-task-execution gate cannot pass until fixed/qualified.
3. Agent Zero version + permission model unverified → Phase 3 Execution Specialist needs bounded-job tests first.
4. Voice chain unverified (physical mic) → Phase 7 gate.
5. Self-evolution not installed → Phase 8.
6. Auto-start unit disabled → reboot = production down (separate risk; approval item).

## 5. Next actions requiring approval

1. Benchmark smoke/full campaign (`strata_baseline_verify.py`) — still gated from 2026-12-27.
2. Create an isolated dev Hermes profile (`~/.hermes/profiles/…`) for Phase 2/3 experiments.
3. Agent Zero version pin + bounded-job acceptance test.
4. `hermes_otel_live.db` cleanup (requires stopping Hermes).
5. Re-enable `strata-jarvis.service` auto-start (config change; must verify it does not double-start the live engine — start-while-running restarts the instance).
6. MTP depth A/B maintenance window (per the published rollback doc).

**Production untouched.** No installs, no config edits, no service changes, no benchmark requests in this audit.