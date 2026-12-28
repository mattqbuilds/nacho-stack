# Jarvis Phase 2 — Capability Research (2026-12-28)

**Status:** research-only deliverable. No installs, no config edits, no service changes were made. Production `:8082` (Qwen4-35B-A3B via Strata) was not stopped, restarted, or reconfigured. The exited `qwen4-8081` container, legacy databases, and existing skills were preserved.

**Authorization:** Phase 2 research authorization (10 priorities, Strata reboot-persistence first). This document is the single published deliverable; Phase 3 requires approval of the gates in §8 before any install or config change.

**Objective (binding):** a dependable Jarvis — not the largest collection of agents. Every addition must demonstrably improve capability, reliability, or task completion without destabilizing the working Qwen4 production service.

---

## 1. Scope and method

- **Method:** read-only host inspection (systemd/podman/proc/CLI state, file reads, one `curl` to the local `/health` endpoint, `strata runtime start --plan` dry run) plus public-source verification (GitHub repos, Hermes docs). Every fact below was verified on 2026-12-28 or cites its source.
- **Constraints honored:** no installs; `strata-jarvis.service` left `disabled`+`inactive` (its recovery design is specified, not applied); no production Hermes profiles created and no Hermes configuration changed; `qwen4-8081`, `hermes_otel_live.db`, and all 1,042+ skills untouched.
- **Version baseline for compatibility claims:** Hermes Agent **v1.1.1 (2026.9.24)**, local git install `4f19896848cf` (2026-12-24), MIT. Strata terminal **0.2.37 (build 0.1.89)**, signed release feed.

---

## 2. Verified ground truth (2026-12-28)

| # | Fact | Verification |
|---|------|--------------|
| F1 | Production engine `:8082` is a **manually launched, Strata-runtime-owned instance**, not a systemd service. Owner host `strata_control.runtime --host jarvis-qwen4-8082` (PID 19194) started **2026-12-26 22:01:35 MST**; instance `ad5b8d5d…`; runtime token `l:112266`; `serve.server` PID 19206; engine PID 19241; vision PID 19226. | `ps`, `~/.local/state/strata/last-run-jarvis-qwen4-8082.json`, `runtime status` |
| F2 | `strata runtime start --profile jarvis-qwen4-8082 --plan` → **`would_start: false`** while the instance is running. The saved runtime profile now carries the MTP serving overrides (`--spec 3 --spec-long-ctx 3072 --lookup-max-t 12`), i.e. **the runtime store, not the launch JSON, is the source of the effective config**. This resolves the Phase 1 JSON-vs-`/proc` discrepancy: launch JSONs are stale; `strata profile edit` persisted overrides. | `strata runtime start --plan`, `TERMINAL_LAUNCH.md` §4 ("The JSON file is a stale copy after profile edits") |
| F3 | `strata-jarvis.service` (user unit) exists but is **wrong for production**: `ExecStart=strata runtime start --profile launch-jarvis-primary --wait 600` (stale 8080/gemma-era profile), `disabled`+`inactive`, drop-in `50-restart-no.conf` forces `Restart=no`. **Linger=yes** is already set, so user units can run at boot without login. | `systemctl --user cat/status`, unit + drop-in files |
| F4 | `strata runtime` CLI provides `start / status / verify / stop / cleanup / restart`. `cleanup` terminates Strata-started servers whose owner died (checked by PID, start time, and command line; **running instances are never touched**). | `strata runtime --help` |
| F5 | `:8082/health` → `{"status":"ok", "loaded":true, "max_context":131072, "api_key":false}` — bound `0.0.0.0` but firewall blocks LAN; no API auth (loopback/firewall is the boundary). | `curl 127.0.0.1:8082/health` |
| F6 | Agent Zero container `agent-zero` (image `docker.io/agent0ai/agent-zero:latest`, created 2026-11-17) runs app `/a0` at git **tag `v2.16`**, commit `2b0b3a4` (2026-11-17) — **matches GitHub's latest release v2.16**. Phase 1's "version unverified" is now **verified**. Web UI `127.0.0.1:5080` (loopback). `~/.agent-zero/.env` sets `AGENT_ZERO_COMPUTER_USE_ENABLED/TRUST_MODE` + `LAST_CONTEXT_*`. **No resource limits** (Memory=0, CpuShares=0), **no SecurityOpt**, restart policy `unless-stopped`. | `podman inspect`, `podman exec … git describe` |
| F7 | **Agent Zero will not survive a reboot**: it is not a quadlet (`~/.config/containers/systemd/` holds only jellyfin+navidrome) and `podman-restart.service` is `disabled`. Same boot gap as Strata. | quadlet dir listing, `systemctl list-unit-files` |
| F8 | Hermes gateway `hermes-gateway.service` (user, `Restart=always`, `After=network-online.target`) is enabled and **will** come back at boot; desktop app unit likewise. So the reboot gap is exactly: **`:8082` + Agent Zero**. | `systemctl --user cat/status` |
| F9 | Advanced Delegation plugin **installed and enabled**: `~/.hermes/plugins/advanced-delegation`, v1.3.0, official (NousResearch), `requires_hermes >=0.22.5` → **compatible with 1.1.1**. Backends: `model_map` (works without profiles) and `profile_routes` (needs `~/.hermes/profiles/` — **absent**). No `delegation:` config present yet; `hermes delegation config` shows nothing set. | plugin dir, `plugin.yaml`, `hermes delegation config` |
| F10 | Durable-task machinery already shipped: `hermes kanban` (persistent SQLite board; `init` idempotent; atomic claims, dependencies, dispatch, reclaim, heartbeat, durable cron notepad/incidents), `hermes cron` (list/create/edit/pause/resume/run/status/runs/incidents/doctor/tick; one job live: repo main-commit check `68b67b70e463`, every 120 min), `--checkpoints` flag + checkpoints tooling (shadow-git workspace protection). `state.db` 432 MB FTS5 + WAL, backups present. | `hermes kanban/cron --help`, `ls ~/.hermes` |
| F11 | Voice hardware present: **Wavo POD USB mic** (card 3, capture device) + ALCS1200A analog. `stt.enabled: true`, local whisper `base`. `~/.cache/huggingface` has a faster-whisper base dir but only **2.6 MiB** — likely incomplete; first transcription may fetch weights (Phase 3 verify item). | `/proc/asound/cards`, `arecord -l`, config, cache size |
| F12 | **`brunosouzas/hermes-kokoro-tts` was archived by its owner 2026-11-30** (read-only). Plugin v0.4.0, MIT, `requires_hermes >=0.22.2`, Linux = PyTorch CPU, ~340 MB model + isolated venv, creates a loopback systemd user unit. The local plugin-catalog entry still lists it (catalog is stale vs. upstream status). | GitHub repo state, `plugin-catalog/kokoro-tts.yaml` |
| F13 | Skills: **1,042 `SKILL.md` files** (Phase 1 reported 1,048 — counting-method difference; both recorded). Name collisions confirmed: `hyperframes` and `test-driven-development` exist at two paths each (one copy of each is unloadable). One external tap: `K-Dense-AI/scientific-agent-skills`. Curator tooling available for agent-created skills. | `find … -name SKILL.md`, `hermes skills tap list` |
| F14 | Computer use: `cua-driver` **0.82.1** installed (pinned), `at-spi-dbus-bus` running, KDE Wayland session. Hermes docs: Linux support = AT-SPI (X11 **and Wayland**), virtual-keyboard input, overlay cursor works on Wayland. `hermes computer-use install/status/doctor` available. Browser tasks are better served by the enabled `hermes-browser-extension` plugin. | `cua-driver --version`, docs `computer-use.md` |
| F15 | Memory/retrieval stack installed: FTS5 `state.db` + `session_search`, `obsidian` plugin (vault `~/Desktop/Mariner`), `honcho` MCP plugin v1.3.3 (connected, 44 tools; `HONCHO_API_KEY` present in `~/.hermes/.env` — value not read), `memory-wiki` plugin, `MEMORY.md`/user profile. | `hermes plugins`, file checks |
| F16 | Strata provenance: **github.com/Niko1221/Strata**, MIT, maintainer Niko1221, actively maintained (13,063 commits; v0.2.37 current). Signed release feed; install under `~/.local/share/strata/terminal/0.1.89/`. | GitHub, `BUNDLE.json` |
| F17 | Self-evolution upstream: **github.com/NousResearch/hermes-agent-self-evolution**, MIT, Python, active. Uses DSPy (Stanford NLP, MIT) + GEPA (gepa-ai, MIT, ICLR 2026 oral); references Darwinian Evolver (AGPL-3.0) as an **external CLI only** — do not vendor it. Phase 1 of its rollout is already implemented locally (skill files present per Phase 1 inventory). | GitHub, Phase 1 inventory |
| F18 | Host resources: 62 GiB RAM (~30 GiB used by Strata model+cache), GPU1 11,140/12,288 MiB (**~1.1 GiB free** — no room for a second 35B engine), `/var/home` 638 GB free. No system cron daemon (Hermes cron + systemd user timers only). Docker absent; rootless Podman only. | Phase 1 inventory + re-verified |

---

## 3. Research matrix (10 priorities)

Classification keys: **INSTALL NOW** (Phase 3, gated) · **BUILD OURS** (local artifact/workflow) · **CONFIGURE/VERIFY** (already installed) · **DEFER** · **REJECT**.

### 3.1 Priority 1 — Strata service persistence  → **CONFIGURE/VERIFY (gated)**

**Verified current state (F1–F5):** the engine is a manually started, runtime-owned instance; the only boot unit is stale (wrong profile, disabled, `Restart=no` drop-in). A reboot today leaves Jarvis inference **down**.

**How the running engine was launched (restriction #1 answered):** `strata runtime start --profile jarvis-qwen4-8082` on 2026-12-26 22:01:35 MST → owner-host process (`strata_control.runtime --host jarvis-qwen4-8082 --shutdown-timeout 30 --startup-wait 600`) → `serve.server` (`--owner-fd 19`, graceful drain when the owner exits) → Strata engine + vision. The runtime store holds the **effective** config (F2); the launch JSON is a stale copy.

**How to restore it safely (design, not applied):**

1. **Idempotency is the safety property.** `strata runtime start` on an already-running profile reports `would_start: false` and exits cleanly (F2) — a boot unit can never double-start the engine. Verify before touching anything: `strata runtime start --profile jarvis-qwen4-8082 --plan`.
2. **Unit shape (proposed, replaces the stale `strata-jarvis.service` content — old file backed up first):**
   - `Type=oneshot`, `RemainAfterExit=yes` (matches current shape; `runtime start` returns after handoff to the owner host).
   - `ExecStart=strata runtime start --profile jarvis-qwen4-8082 --wait 600`.
   - `WantedBy=default.target` (Linger already `yes`, F3).
   - Replace the stale `50-restart-no.conf` drop-in (it was a workaround for the 8080/gemma conflict; `Restart` is meaningless for `oneshot`+`RemainAfterExit`).
   - Do **not** use `--die-with-pid` (that flag is for app-owned instances).
3. **Startup ordering:** Strata is local (no network dependency). Optional hardening: add `After=strata-jarvis.service` to a `hermes-gateway.service` drop-in so the gateway starts after inference; the gateway's `Restart=always` already self-heals if Strata is slow, so ordering is nice-to-have, not required. GPU drivers load early on Bazzite; no `After=` needed for them.
4. **Health path:** `strata runtime verify --profile jarvis-qwen4-8082` + `runtime status` + `curl :8082/health` (F5) — usable by a Phase 3 cron health job (§3.10).
5. **Orphan hygiene:** `strata runtime cleanup` reaps servers whose owner died and never touches running instances (F4) — safe as a maintenance step, not in the boot path.

| Required field | Value |
|---|---|
| Official URL | https://github.com/Niko1221/Strata (upstream); unit file is local: `~/.config/systemd/user/strata-jarvis.service` |
| Maintainer / license | Niko1221 / MIT (F16) |
| Version / status | Terminal 0.2.37 (build 0.1.89), actively maintained (13,063 commits) |
| Hermes 1.1.1 compat | N/A for the unit; the `:8082` OpenAI-compatible endpoint is already the production provider |
| Exact install commands (Phase 3, gated) | 1) `cp ~/.config/systemd/user/strata-jarvis.service ~/.config/systemd/user/strata-jarvis.service.bak-20261228` 2) edit `ExecStart` to `--profile jarvis-qwen4-8082`, remove stale drop-in 3) `systemctl --user daemon-reload` 4) dry-run: `strata runtime start --profile jarvis-qwen4-8082 --plan` (expect `would_start:false` while live) 5) **only in an approved maintenance window**: `systemctl --user enable --now strata-jarvis.service`, then a real boot test |
| Dependencies / resources | None new — wraps the existing CLI and the existing instance (0 MiB VRAM, 0 MiB RAM added) |
| Security / permissions | Runs as user `nacho`; no new privileges; GPU access via existing driver stack |
| Existing overlap | The stale unit itself; nothing else manages `:8082` at boot |
| Acceptance tests | (a) `--plan` shows `would_start:false` on the live instance; (b) after enable, `systemctl --user start strata-jarvis.service` is a clean no-op; (c) `runtime verify` green; (d) `/health` `loaded:true`; (e) **reboot test in a maintenance window** — the only true acceptance |
| Rollback | `systemctl --user disable --now strata-jarvis.service`; restore `.bak` unit; `daemon-reload`. The live engine is untouched by any of these (it runs under the owner host, not systemd) |

**Why first:** an assistant that cannot recover its inference service after a reboot is not production-ready (user's explicit priority). This is the only change that converts "Jarvis is down after every reboot" into "Jarvis comes back by itself" — the highest reliability value per unit of risk.

### 3.2 Priority 2 — Hermes Advanced Delegation  → **CONFIGURE/VERIFY**

**Verified current state (F9):** plugin installed, enabled, v1.3.0, official, compatible with Hermes 1.1.1. `model_map` backend works **today** without profiles; `profile_routes` requires `~/.hermes/profiles/` (absent — creating production profiles is restriction #2 and an approval gate). No delegation config exists yet.

| Required field | Value |
|---|---|
| Official URL | Bundled with Hermes: https://github.com/NousResearch/hermes-agent (plugin at `~/.hermes/plugins/advanced-delegation`); skill: `plugin:advanced-delegation:model-routing` |
| Maintainer / license | NousResearch / MIT (Hermes Agent) |
| Version / status | Plugin v1.3.0, ships with the 1.1.1 install; maintained upstream |
| Hermes 1.1.1 compat | `requires_hermes >=0.22.5` → **yes** |
| Exact install commands | None — already installed. Phase 3 configure: `hermes plugins` (verify enabled) → set `delegation.*` keys / plugin `backend: model_map`, `router.enabled`, `router.model` via approved config edit |
| Dependencies / resources | Python plugin in-process; negligible. `max_concurrent_children` defaults to 3 |
| Security / permissions | Subagents inherit the same host/user — isolation is **logical** (profile/model boundary), not OS-level. Hard isolation would need containers (later, gated) |
| Existing overlap | Built-in `delegate_task` tool (parallel children); the plugin adds model routing, profile routes, slash commands, and a dashboard |
| Acceptance tests | (a) `hermes delegation config` reflects the chosen backend; (b) a routed test task executes with the intended model override; (c) subagent transcripts visible via dashboards; (d) no regression in default `delegate_task` behavior |
| Rollback | `hermes plugins disable advanced-delegation` or remove the config keys; no state to clean |

**Recommendation:** configure `model_map` now (Phase 3) — it needs no profiles and no new software. Defer `profile_routes` until the dev-profile gate (§8 G3) is approved; specialist isolation for Phase 3 workers is exactly what `profile_routes` is for.

### 3.3 Priority 3 — Agent Zero integration  → **CONFIGURE/VERIFY (gated)**

**Verified current state (F6–F7):** container running, **v2.16 verified** (matches upstream latest release), MIT, Kali-based image (upstream's choice), loopback-only UI `127.0.0.1:5080`, computer-use env configured, **no resource limits, no boot persistence**.

| Required field | Value |
|---|---|
| Official URL | https://github.com/agent0ai/agent-zero · image `docker.io/agent0ai/agent-zero` |
| Maintainer / license | Agent Zero s.r.o / **MIT** (verified in-container `/a0/LICENSE`) |
| Version / status | **v2.16** (commit `2b0b3a4`, 2026-11-17) = current latest release; upstream active (5 releases/90 days, 61 contributors) |
| Hermes 1.1.1 compat | No native Hermes bridge exists — integration is via the loopback web/API on `:5080` or `podman exec`; Hermes drives it as an external worker. Compatible (no version coupling) |
| Exact install commands | None (running). Phase 3, gated: pin the image to `v2.16` (replace `:latest`), convert to a **quadlet** `~/.config/containers/systemd/agent-zero.container` (matching the jellyfin/navidrome pattern) with a memory cap (e.g. `MemoryMax=4G` — currently unlimited), `systemctl --user daemon-reload && systemctl --user enable --now agent-zero.container` |
| Dependencies / resources | Already running (~0 new). Quadlet adds 0 runtime cost; the cap is a *reduction* of unbounded usage |
| Security / permissions | Loopback UI only (good). Kali base = wide attack surface (upstream default). No seccomp/AppArmor profile, no limits today. Do **not** expose `:5080`. Container boundary is the isolation model |
| Existing overlap | OpenJarvis execution lane (historical, 1.0.4); Hermes `delegate_task` subagents. AZ's role should be **bounded background jobs**, not chat |
| Acceptance tests | (a) `podman exec agent-zero git -C /a0 describe --tags` == pinned tag; (b) one bounded job end-to-end (submit via loopback UI/API, complete within caps, artifact returned); (c) reboot test: quadlet brings it back; (d) `:5080` still loopback-only after changes |
| Rollback | `systemctl --user disable --now agent-zero.container`, remove quadlet, restart the old `podman run` shape; image untouched |

**Recommendation:** verify + pin + quadlet (gated). The bounded-job acceptance test must be defined and run before AZ earns a place in the architecture — otherwise it stays a curiosity, not a capability.

### 3.4 Priority 4 — Task checkpointing  → **CONFIGURE/VERIFY**

**Verified current state (F10):** Hermes ships the full durable-task stack: `kanban` (SQLite board, **atomic claims = duplicate-task prevention**, dependencies, dispatch, stale reclaim, heartbeat, durable notepad/incidents), `cron` (durable runs, incidents, retry), `--checkpoints` (shadow-git workspace protection, save/restore/pause/resume), FTS5 `state.db` with backups.

| Required field | Value |
|---|---|
| Official URL | Built into Hermes (https://github.com/NousResearch/hermes-agent); docs: `user-guide/features/kanban.md`, `checkpoints`, `cron` |
| Maintainer / license | NousResearch / MIT |
| Version / status | Ships with 1.1.1; kanban dispatcher now runs inside the gateway (the standalone `daemon` subcommand is deprecated) |
| Hermes 1.1.1 compat | **Yes** (native) |
| Exact install commands | None. Phase 3 configure: `hermes kanban init` (idempotent), create task boards for multi-step work, `hermes cron doctor`; enable `--checkpoints` for long sessions |
| Dependencies / resources | SQLite + shadow git on disk only; negligible RAM |
| Security / permissions | Local files only; no network |
| Existing overlap | The one live cron job (repo check); session history in `state.db`. Kanban adds dependency graphs, atomic claiming, and worker dashboards on top |
| Acceptance tests | (a) two workers attempting one task → exactly one claim wins; (b) interrupted task resumes via checkpoint/restore; (c) `cron doctor` clean; (d) duplicate submission of the same task is rejected/queued, not double-executed |
| Rollback | `hermes kanban` data is local SQLite (remove board); checkpoints pruned via checkpoints tooling |

**Recommendation:** configure, don't build. This directly answers "durable state, recovery, retries, duplicate-task prevention" with shipped, tested machinery. Build-ourselves is only needed if a workflow outgrows kanban (unlikely near-term).

### 3.5 Priority 5 — Memory and retrieval  → **CONFIGURE/VERIFY**

**Verified current state (F15):** FTS5 `state.db` (432 MB + WAL, backups present) with `session_search`; `obsidian` plugin (vault `~/Desktop/Mariner`); `honcho` MCP v1.3.3 connected (44 tools, key present — value not read); `memory-wiki` plugin; `MEMORY.md` + user profile.

| Required field | Value |
|---|---|
| Official URL | Hermes native (FTS5, memory tool, session_search) + plugins from https://github.com/NousResearch/hermes-agent catalog; honcho MCP per its plugin manifest |
| Maintainer / license | NousResearch / MIT (native + obsidian/memory-wiki); honcho per its own manifest (not re-verified this phase) |
| Version / status | All installed and enabled under 1.1.1 |
| Hermes 1.1.1 compat | **Yes** |
| Exact install commands | None. Phase 3: verify each surface end-to-end and **document the hierarchy** (see overlap) |
| Dependencies / resources | 0 new (stores exist; honcho is a network MCP — data leaves the host, noted) |
| Security / permissions | `state.db` holds conversation history (Phase 1 flagged the legacy `hermes_otel_live.db` — cleanup stays gated, §8 G6); honcho = cloud dependency; obsidian vault is local |
| Existing overlap | **Five retrieval layers** (MEMORY.md, session_search/FTS5, honcho, obsidian, memory-wiki) — this is the real risk: ambiguous "where does this fact live?" The fix is documentation + conventions, not new software |
| Acceptance tests | (a) `session_search` returns a known past turn; (b) honcho `chat` answers from peer context; (c) obsidian read/write round-trip in the vault; (d) a written hierarchy doc exists in `docs/jarvis/` |
| Rollback | Disable individual plugins; no data migration involved |

### 3.6 Priority 6 — Computer use  → **CONFIGURE/VERIFY**

**Verified current state (F14):** `cua-driver` 0.82.1 (pinned) installed; AT-SPI bus running; KDE Wayland session; Hermes docs confirm Linux = AT-SPI on **X11 and Wayland** with virtual-keyboard input; overlay cursor works on Wayland. `hermes computer-use doctor` available. Browser tasks: the enabled `hermes-browser-extension` plugin is the better path.

| Required field | Value |
|---|---|
| Official URL | cua-driver per Hermes `computer-use` toolset (pinned package); docs `user-guide/features/computer-use.md`; browser lane: `hermes-browser-extension` plugin (bundled) |
| Maintainer / license | Hermes project / MIT (driver package pinned by Hermes) |
| Version / status | 0.82.1 installed; doctor never run this phase |
| Hermes 1.1.1 compat | **Yes** (toolset ships with 1.1.1) |
| Exact install commands | None. Phase 3 verify: `hermes computer-use status` → `hermes computer-use doctor` (health matrix) → one bounded, read-only exercise (screenshot + window list) in a supervised window |
| Dependencies / resources | 0 new (AT-SPI already running) |
| Security / permissions | Desktop control is high-privilege; scope to specific apps. Wayland's portal-based input model is a safety *plus* (no raw X11 input injection). Keep the browser lane for web tasks |
| Existing overlap | `hermes-browser-extension` (browser), `cua-driver` skills pack (optional `cua-driver skills install`) |
| Acceptance tests | (a) doctor matrix green on Wayland; (b) one read-only exercise completes without touching production apps; (c) no `:8082`/Hermes interference during the exercise |
| Rollback | `hermes plugins disable computer_use`; driver binary is pinned and inert when disabled |

### 3.7 Priority 7 — Skills and plugins audit  → **BUILD OURS (report) · DEFER (removals)**

**Verified current state (F13):** 1,042 `SKILL.md` files (Phase 1: 1,048 — counting difference recorded, not a discrepancy to "fix" silently). Two confirmed name collisions (`hyperframes`, `test-driven-development` — one copy of each is unloadable). 1,023 skills sit in the flat root (uncategorized). One tap: `K-Dense-AI/scientific-agent-skills`. Curator tooling exists for agent-created skills. 9 plugins enabled, 2 disabled; the local plugin catalog still lists the **archived** kokoro-tts entry (F12).

| Required field | Value |
|---|---|
| Official URL | Local audit of `~/.hermes/skills/` + `~/.hermes/plugins/`; tap catalog `K-Dense-AI/scientific-agent-skills` (https://github.com/K-Dense-AI/scientific-agent-skills) |
| Maintainer / license | Local content (mixed provenance; per-skill frontmatter) / K-Dense-AI tap per its repo |
| Version / status | Snapshot audited 2026-12-28 |
| Hermes 1.1.1 compat | All loaded skills are 1.1.1-loaded by definition; collisions are the only defect found |
| Exact install commands | None. Phase 3: produce a **dedup report** (collision paths, near-duplicate topics, stale entries); removals only after approval (restriction: no skill removals during the audit) |
| Dependencies / resources | 0 |
| Security / permissions | Skill content is prompt material — an audit should also flag any skill with suspicious instructions (not done this phase; Phase 3 item) |
| Existing overlap | The two collisions; the stale kokoro catalog entry; broad topical overlap between security-skills and built-in tool guidance (review, don't mass-delete) |
| Acceptance tests | (a) dedup report published; (b) after approval + backup, removed skills' functions still covered or intentionally dropped; (c) `hermes skills list` loads without collision warnings |
| Rollback | Skills are files — full backup before any removal; restore to revert |

**Classification note:** the *report* is build-ourselves; *removals* are deferred (gated). No new skills are recommended — the objective is reliability, not breadth.

### 3.8 Priority 8 — Self-evolution  → **BUILD OURS (gated) — upstream repo INSTALL NOW candidate**

**Verified current state (F17):** upstream repo MIT/active; Phase 1 of its rollout already implemented locally (skill files present). Phases 2–5 (isolated profile, DSPy+GEPA eval loop, regression gates, cron) are the remaining work and all touch config or create profiles → gated.

| Required field | Value |
|---|---|
| Official URL | https://github.com/NousResearch/hermes-agent-self-evolution |
| Maintainer / license | NousResearch / **MIT**. DSPy (Stanford NLP, MIT), GEPA (gepa-ai, MIT, ICLR 2026 oral). Darwinian Evolver is **AGPL-3.0** — external CLI only, never vendored |
| Version / status | Active repo; install method per its README (`git clone` + `pip install -e ".[dev]"` into an isolated venv) |
| Hermes 1.1.1 compat | Designed for Hermes; eval traffic can target the local `:8082` OpenAI-compatible endpoint (no cloud cost) |
| Exact install commands (Phase 3, gated) | `git clone https://github.com/NousResearch/hermes-agent-self-evolution ~/src/hermes-agent-self-evolution` → `python3 -m venv ~/.hermes/profiles/selfevolve/.venv` (isolated — G3) → `pip install -e ".[dev]"` → run eval against `http://127.0.0.1:8082/v1` with a golden task set |
| Dependencies / resources | ~1–2 GB venv (dspy/datasets/transformers), **0 GPU** (API-bound evals), eval traffic stays local |
| Security / permissions | Isolated venv + isolated profile; **must never write production config or skills**; regression gate compares before/after on a fixed golden set |
| Existing overlap | Curator (agent-created skill maintenance) is the lighter-weight cousin; self-evolution adds measurable optimization |
| Acceptance tests | (a) eval runs in the isolated env without touching production; (b) golden-set regression harness passes before any skill/prompt change is adopted; (c) production `:8082` unaffected during eval |
| Rollback | Delete venv + clone; nothing in production references it until adoption |

**Recommendation:** defer until G1–G3 land (reliability first), then build the isolated workflow. This is the one area where "build ourselves" is genuinely right: the upstream gives the primitives, but the regression-gate discipline is local work.

### 3.9 Priority 9 — Voice  → **CONFIGURE/VERIFY (STT) · INSTALL NOW gated (TTS)**

**Verified current state (F11–F12):** physical mic present (Wavo POD USB, capture-capable); `stt.enabled: true` with local whisper `base`; whisper cache exists but is only 2.6 MiB (verify on first run). TTS: the catalog's kokoro-tts plugin is **archived upstream** (2026-11-30) — pinned, MIT, self-contained, Linux PyTorch CPU, ~340 MB model + isolated venv, loopback systemd user unit. Built-in alternatives: Edge TTS (no key, needs network), NeuTTS (local, needs espeak-ng — `dnf` is blocked on Bazzite; rpm-ostree path exists).

| Required field | Value (kokoro-tts plugin) |
|---|---|
| Official URL | https://github.com/brunosouzas/hermes-kokoro-tts · catalog entry `plugin-catalog/kokoro-tts.yaml` |
| Maintainer / license | Bruno Souza (@brunosouzas) / **MIT** (Kokoro-82M model Apache-2.0; Linux inference via `kokoro` Apache-2.0) |
| Version / status | Plugin v0.4.0; **repo archived 2026-11-30 (read-only)** — no future updates; pinned model revisions |
| Hermes 1.1.1 compat | `requires_hermes >=0.22.2` → **yes**; Linux x86_64 supported per catalog |
| Exact install commands (Phase 3, gated) | 1) `hermes plugins search kokoro` (confirm identifier) 2) `hermes plugins install kokoro-tts --ref <pinned-40-char-sha>` (pin despite archive — the pin is the safety) 3) its installer creates the loopback venv + systemd user unit 4) set `tts.provider` per its README |
| Dependencies / resources | ~340 MB model + ~1.3 GB venv (disk); CPU-only inference; ~0.5–1 GiB RAM resident when the server runs; **0 VRAM** |
| Security / permissions | Loopback-only server; nothing leaves the machine; creates a systemd **user** unit (boot-visible — note for the persistence audit) |
| Existing overlap | Built-in `text_to_speech` tool + edge/NeuTTS providers; `housemate_announce` for room speech |
| Acceptance tests | (a) record 5 s from the Wavo POD → whisper transcribes (first-run model fetch verified); (b) Hermes replies; (c) TTS speaks the reply sentence-by-sentence; (d) full loop latency acceptable; (e) server binds loopback only |
| Rollback | `hermes plugins uninstall kokoro-tts` (or disable); remove its user unit; `tts.provider` back to built-in |

**Honest classification:** the brief asks for the Kokoro pipeline, and the plugin is installable — but an **archived upstream** is not reliability-grade for a production voice lane without a pin and an explicit risk note. Recommendation: **install now (gated) with `--ref` pin**, and keep built-in Edge TTS as the zero-install interim if the gate is declined. STT side is already installed — verify only.

### 3.10 Priority 10 — Scheduled automation  → **CONFIGURE/VERIFY**

**Verified current state (F10):** Hermes cron scheduler runs inside the gateway (one job: repo main-commit check, `68b67b70e463`, every 120 min, script `~/.hermes/scripts/check_repo_main.sh`); systemd user timers exist (e.g. `openjarvis-archive.timer`); no system cron daemon; `hermes pause/resume` for maintenance windows; kanban notify-subscribe + housemate announce for notifications.

| Required field | Value |
|---|---|
| Official URL | Hermes native cron (https://github.com/NousResearch/hermes-agent); docs `user-guide/features/cron.md` |
| Maintainer / license | NousResearch / MIT |
| Version / status | Ships with 1.1.1; `doctor`/`incidents`/`notepad` subcommands available |
| Hermes 1.1.1 compat | **Yes** |
| Exact install commands | None. Phase 3: `hermes cron create` for (a) `:8082` liveness (`/health` check), (b) Agent Zero container liveness, (c) disk/RAM headroom — delivery **to the user's chat only**; `hermes cron doctor` after |
| Dependencies / resources | In-process scheduler; negligible |
| Security / permissions | Jobs run as user `nacho`; script-only jobs preferred for health checks; **any job that posts/sends outside the user's chat gets its own approval card** (standing rule) |
| Existing overlap | Repo-check job (keep); systemd timers (keep separate — different failure domains) |
| Acceptance tests | (a) new health jobs run and report clean; (b) a simulated `:8082` down (in a test window) triggers the alert; (c) `cron doctor` clean; (d) pause/resume works for maintenance |
| Rollback | `hermes cron remove <job>` per job |

---

## 4. Classification summary

| # | Item | Classification | Gate |
|---|------|----------------|------|
| 1 | Strata boot-recovery unit (`strata-jarvis.service` fix) | CONFIGURE/VERIFY | G1 |
| 2 | Advanced Delegation (`model_map` config) | CONFIGURE/VERIFY | — (config edit, Phase 3) |
| 3 | Advanced Delegation (`profile_routes` + profiles) | DEFER | G3 |
| 4 | Agent Zero pin + quadlet + limits | CONFIGURE/VERIFY | G2 |
| 5 | Agent Zero bounded-job integration test | BUILD OURS (test harness) | after G2 |
| 6 | Kanban + cron + checkpoints durable-task setup | CONFIGURE/VERIFY | Phase 3 |
| 7 | Memory/retrieval hierarchy doc + verification | BUILD OURS (doc) + VERIFY | — |
| 8 | Computer-use doctor + bounded exercise | VERIFY | supervised window |
| 9 | Skills dedup report | BUILD OURS | report now, removals G8 |
| 10 | Self-evolution isolated workflow | BUILD OURS (upstream install) | G3+G5 |
| 11 | Kokoro TTS plugin (pinned) | INSTALL NOW | G4 |
| 12 | Voice STT verification (mic → whisper) | VERIFY | — |
| 13 | Cron health-check jobs | CONFIGURE/VERIFY | delivery rule |
| 14 | Second 35B engine on GPU1 | **REJECT** (1.1 GiB free; F18) | — |
| 15 | Vendoring Darwinian Evolver (AGPL) | **REJECT** (external CLI only) | — |
| 16 | New breadth skills/agents beyond the above | **REJECT** (objective: dependable, not largest) | — |

---

## 5. Recommended architecture

**Principle:** reliability tiers first, capability second. Nothing joins the architecture without a recovery story and an acceptance test.

```
TIER 0 — INFERENCE (production, protected)
  GPU1 RTX 3060 12G ──> strata runtime owner-host ──> :8082 Qwen4-35B-A3B
                          (11.1 GiB VRAM, 13 GiB conversation cache)
        boot entry: strata-jarvis.service  [G1 — idempotent runtime start]

TIER 1 — AGENT (existing, persistent)
  hermes-gateway.service (Restart=always, enabled)  ──> desktop + CLI
    ├─ advanced-delegation (model_map) ──> subagents  [profile_routes after G3]
    ├─ kanban.db ──> durable tasks: atomic claims, deps, dispatch, reclaim
    ├─ cron jobs ──> repo check (existing) + :8082/AZ/disk health checks
    └─ voice: Wavo POD mic ──> whisper base (local STT) ──> gateway
              └─ TTS: kokoro server (loopback) [G4] / built-in interim

TIER 2 — BOUNDED WORKERS (optional, capped)
  agent-zero.container quadlet [G2] ──> :5080 loopback ──> bounded jobs only
  (no chat role; resource-capped; version-pinned v2.16)

ISOLATED — SELF-IMPROVEMENT (never touches production)
  self-evolution venv + dev profile [G3+G5] ──> eval vs :8082 ──> regression gate
```

**What stays as-is (deliberately):** the live `:8082` instance and its runtime store; `qwen4-8081` (exited, preserved); jellyfin/navidrome quadlets; the repo-check cron job; all existing skills and plugins.

---

## 6. Dependency map

```
G1 (strata unit) ─────────────┐
                              ├──> :8082 healthy at boot ──> gateway model calls succeed
G2 (AZ quadlet) ──────────────┘    (gateway already Restart=always)

:8082 ──> delegation model_map (no deps) ──> profile_routes (needs G3 profiles)
:8082 ──> cron health jobs (no deps)
:8082 ──> self-evolution evals (needs G3 isolated env; G5 budget)
kanban init ──> multi-step task durability (no external deps)
mic+whisper ──> STT verify (no deps) ──> TTS install (G4) completes the loop
G2 ──> AZ bounded-job test harness (needs AZ pinned first)
skills dedup report ──> G8 removals (needs backup + approval)
```

No item in this map requires new GPU memory. The only hard resource constraint remains GPU1 (~1.1 GiB free) — which is why a second engine is rejected and why every worker is CPU/container-bound.

---

## 7. Implementation order (Phase 3 proposal)

1. **G1 — Strata persistence** (user's priority 1): unit fix → dry-run verify → maintenance-window enable + reboot test. *Highest reliability value; unblocks everything that assumes `:8082` exists at boot.*
2. **G2 — Agent Zero quadlet + pin + cap**, then the bounded-job acceptance test. *Closes the second boot gap.*
3. **Durable-task setup** (no gate beyond approval): `hermes kanban init`, cron health jobs (`:8082`, AZ, disk), checkpoints for long sessions.
4. **Delegation `model_map` config** (no profiles needed); `profile_routes` waits for G3.
5. **Voice**: STT verification (mic → whisper, first-run fetch) → **G4** kokoro install (pinned) → full-loop acceptance test.
6. **Computer-use**: doctor + one bounded read-only exercise (supervised window).
7. **Skills dedup report** (this doc's follow-up artifact); removals only via **G8**.
8. **G3 dev profile** → **G5 self-evolution** isolated workflow + regression harness.

Rationale: reliability (1–3) before capability (4–8); every step is independently reversible; no step requires touching the production engine.

---

## 8. Estimated resource costs

| Item | Disk | RAM (idle) | VRAM | CPU | Network |
|------|------|-----------|------|-----|---------|
| Strata unit fix | ~0 | 0 | 0 | 0 | none (local) |
| AZ quadlet + cap | ~0 | 0 new (cap reduces unbounded use) | 0 | minimal | none |
| Kanban + cron + checkpoints | <100 MB | ~0 | 0 | minimal | none |
| Delegation config | 0 | ~0 | 0 | API-bound | none new |
| Kokoro TTS (if G4 approved) | ~1.7 GB (model 340 MB + venv ~1.3 GB) | ~0.5–1 GiB resident | **0** (CPU) | moderate on synth | none (loopback) |
| Self-evolution (if G5 approved) | ~1–2 GB venv | 0 idle | 0 | eval bursts | local `:8082` only |
| Computer-use verify | 0 | 0 | 0 | 0 | none |
| **Worst-case total** | **~3 GB** | **~1 GiB** | **0** | — | **0 external** |

Production footprint is unchanged by every item in this plan.

---

## 9. Approval gates (consolidated)

| Gate | What | Why it's gated | Test before enabling |
|------|------|----------------|---------------------|
| **G1** | Strata boot unit: fix profile ref, remove stale drop-in, `enable`, reboot test | Touches boot path; user said research-only until approved | `--plan` idempotency + `runtime verify` + `/health`; reboot test in a window |
| **G2** | Agent Zero: pin `v2.16`, quadlet, memory cap | Boot path + resource policy change | version check + bounded-job test |
| **G3** | Create dev Hermes profile(s) under `~/.hermes/profiles/` | Restriction #2: no production profiles/config changes | profile loads, isolated from default profile |
| **G4** | Install kokoro-tts plugin (pinned `--ref`) | New software + new user unit | archived-upstream risk acknowledged; loopback binding verified |
| **G5** | Self-evolution isolated env + eval budget | Creates venv; eval load on `:8082` | golden-set regression harness defined first |
| **G6** | `hermes_otel_live.db` cleanup | Requires stopping Hermes (Phase 1 carry-over) | backup first; Hermes restart path tested |
| **G7** | MTP A/B maintenance window | Stops `:8082` (Phase 1 carry-over) | baseline harness green first |
| **G8** | Skills removals after dedup report | Restriction: no removals during audit | full backup + coverage check |

Standing rule: any cron job or worker that delivers output anywhere outside the user's own chat gets its own approval card.

---

## 10. Recommended installation sequence (for approval)

1. **Strata persistence (G1)** — the reboot fix. Everything else assumes `:8082` comes back.
2. **Agent Zero persistence (G2)** — second boot gap closed; pin + cap + bounded-job test.
3. **Durable tasks** — kanban init, cron health jobs, checkpoints (approval-level config, no new software).
4. **Delegation `model_map`** — routing without profiles.
5. **Voice** — STT verify, then kokoro (G4) if approved; built-in TTS as interim otherwise.
6. **Computer-use doctor** — supervised, read-only.
7. **Skills dedup report** — publish; removals later via G8.
8. **Self-evolution (G3+G5)** — last, because it's the only item that can touch agent behavior, and it stays isolated until the regression gate proves it safe.

**Phase 2 ends here.** Nothing in §9–§10 has been executed. Awaiting approval to proceed to Phase 3.

---

## 11. Non-actions and open items

- **Not done (by design):** no installs; no unit enabled; no profiles; no config edits; no `qwen4-8081`/legacy-DB/skill removals; no benchmark requests; `:8082` untouched.
- **Open items for Phase 3:** (a) whisper cache completeness (2.6 MiB dir — verify on first transcription); (b) honcho plugin manifest license (not re-verified this phase); (c) skills security-content review (flagged skills, not removed); (d) `strata runtime restart` semantics for crash recovery beyond boot (unit is oneshot; engine self-restarts servers, but the owner-host restart story under systemd should be exercised in the G1 window); (e) exact `hermes checkpoints` subcommand syntax (flag verified; subcommand surface to confirm in Phase 3).
- **Counting note:** 1,042 vs 1,048 skills — both figures recorded; the audit uses the 2026-12-28 count.