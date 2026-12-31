# Jarvis Evolution — Orchestrator Architecture Decisions (Phase 3+)

Date: 2026-12-30 · Author: default Hermes profile (primary orchestrator)
Input: `/var/home/nacho/.hermes/profiles/research/reports/jarvis-ecosystem-research-2026-12-30.md` (read + verified against live state)

## Baseline verification (orchestrator, 2026-12-30)

Re-verified before deciding:

- `q4xl-8082` up, `/health` ok; production model/flags untouched.
- Agent Zero up (127.0.0.1:5080); `jarvis-8083-proxy` active (LAN 192.168.0.32:8083 → 127.0.0.1:8082).
- `jarvis-mission.service` + observer active (previous AFK validation mission; state.json shows INITIAL_AUDIT loop — separate mission, not hijacked here).
- Kanban: `~/.hermes/kanban.db` exists, **zero tasks** — no prior mission task; creating evolution tasks now.
- Disk: 636 GB free on /var/home (nvme0n1p3, 929 GB total, 32% used). 38.8 GB download is safe.
- RAM: 62 GiB total, ~22 GiB available. GPU0 (3060 Ti): 315 MiB free. GPU1 (3060): 1.9 GiB free. **No headroom for a second model instance while production runs.**
- Memory state: `hermes memory status` → Provider: **(none — built-in only)**. Plugins `hindsight` + `honcho` are installed and in `plugins.enabled` but **neither is an active provider** (no `memory.provider` key). The live external memory path is the **Honcho MCP server** (`mcp_servers.honcho`, 44 tools active in session).

## Decisions

### D1 — Tool-reliability test harness: APPROVE, build now (priority 1)

Nothing in the acceptance suite measures tool-selection/argument correctness, retries, or honest failure. Build a harness against the production OpenAI-compatible endpoint (:8082) that validates `tool_calls` JSON structure and argument correctness on a fixed prompt battery, plus failure-reporting behavior. Small request volume; no production config changes. Deliverable: script + raw results under `docs/jarvis/evolution-20261230/evidence/`.

### D2 — Memory duplication: RESOLVED 2026-12-30 → built-in memory is the single path

Facts (live inspection, refined during execution): the research flagged "both Hindsight and Honcho enabled", but **neither plugin was an active provider** (`hermes memory status` → Provider: none). Worse, the Honcho **MCP** path — the only wiring that looked "live" — was **broken**: every call failed with `Missing workspace_id` (no workspace header on the connection, no workspace ID stored anywhere locally), and the bearer token in `.env` is **invalid** against the Honcho API (`{"detail":"Invalid API key"}`). External Honcho recall was delivering nothing.

Actions taken (all reversible):
- Disabled `hindsight` + `honcho` plugins (`hermes plugins disable`; gateway hot-reloaded).
- Removed the dead `honcho` MCP server via `manage_connections remove` (44 dead tools out of the catalog; `hermes mcp list` → none).
- Backup: `~/.hermes/config.yaml.bak-evolution-20261230` + plugin state restorable via `hermes plugins enable <name>`.

Result: single memory path = built-in MEMORY.md/USER.md injection + `session_search` FTS5 (the path that passed the Dec-28 gate). Rollback = restore backup. If Honcho is ever wanted again: `hermes memory setup honcho` (fresh creds + workspace), then re-add the MCP server — do not re-enable both plugins.

### D3 — Isolated llama.cpp metrics/MTP benchmark: APPROVE plan, execution BLOCKED on GPU headroom

Production container untouched (protected). A second full-model instance needs ~7 GiB VRAM; GPU0 has 315 MiB free, GPU1 1.9 GiB. Decision: write the ready-to-run isolated benchmark script now (same flags + `--metrics`, read-only model mount, spare port); execution requires a maintenance window or freed GPU0 memory. Status: **PENDING (script ready)**, not FAIL. Production `--metrics` enablement remains a protected operation requiring explicit authorization.

### D4 — Hermes-adapted Qwen4 model: download APPROVED (disk verified), benchmark PENDING

636 GB free ≫ 38.8 GB. Start background download of `netprojects/Qwen4-35B-A3B-hermes-adapted-GGUF` Q4_K_XL now (reversible: delete file). Benchmarking in isolation needs the same GPU/RAM window as D3 → staged, then benchmarked when a window opens (or a CPU-limited token-efficiency smoke run if resources allow). Vendor claims are unquantized-measured; benchmark must use agentic workloads (tool-call accuracy, task completion), not trivia.

### D5 — Voice benchmark: APPROVE, CPU-only

Kokoro `bf_emma` + `bf_alice` (primary candidates, Apache 2.0, CPU) and Piper `en_GB-alba-medium` (lightweight fallback) vs existing `en_US-lessac-medium` baseline. All CPU → inference GPU protected. License recorded per voice. STT (faster-whisper int8 CPU) deferred to a follow-up; not part of this batch.

### D6 — CUA KDE matrix: APPROVE light matrix, foreground-only expectations

Run read-only/light capability checks (window discovery, capture state, kwin-capture status) and document: KDE/KWin = experimental upstream, target-addressed input is foreground-only (RFC trycua/cua#3506 blocked), community helper is ABI-bound to KWin 6.8.4. No replacement of working integration.

### D7 — Gateway security review: findings recorded

1. **8742 binds 0.0.0.0** (8743 loopback-only). firewalld FedoraWorkstation zone lists no open ports (target default, only dhcpv6-client) → likely not LAN-exposed, but binding should be confirmed intentional or changed to loopback. Needs user confirmation of intent before change.
2. **`hermes_otel_live.db`** left over from Hermes 1.x holds **full prompts and responses** (content_capture=full). Migration guide says delete after stopping Hermes. Destructive data change → flagged for user, not deleted unilaterally.
3. navidrome/jellyfin on 0.0.0.0 — pre-existing media stack, listed, out of scope.
4. `qwen4-8081`: see D8.
5. Honcho bearer token lives in `~/.hermes/.env` — file permissions checked (recorded in evidence).

### D8 — Stale `qwen4-8081` container: RETAIN (do not remove)

Ownership established: it is the documented isolated OpenJarvis IQ4_XS rollout (`docs/jarvis/qwen4-8081-rollout.md`); OpenJarvis config still points at `127.0.0.1:8081`. Exited cleanly (exit 0), consumes no runtime resources, restart is one documented command. Removal would free ~32 GiB disk but break a referenced stack. Decision: **retain**; revisit only if OpenJarvis is decommissioned (user decision).

### D9 — No new RAG infrastructure; no additional memory providers

Existing search (ripgrep `search_files`, `session_search` FTS5, Obsidian plugin) meets acceptance needs. Defer any indexing work to functional-test evidence.

## Execution order

1. D2 memory dedupe (config backup → disable 2 plugins → verify MCP path intact)
2. D1 tool-reliability harness build + smoke run
3. D4 model download (background)
4. D5 voice benchmark (CPU)
5. D7 security write-up finalize
6. D6 CUA light matrix
7. D3 benchmark script staged (execution pending window)
8. Final report + kanban updates
## User decisions — Round 2 (2026-12-30, Nacho)

### D10 — GPU maintenance window: NOT authorized yet
Stage everything first: exact rollback commands, model availability, disk-space checks, benchmark duration, production restart verification. Do not stop production until explicit authorization. → `GPU_RUNBOOK.md` written; both bench scripts rewritten podman-based and preflight-guarded (they abort if production is still running).

### D11 — 0.0.0.0:8742: investigate, do not rebind
Investigation complete (SECURITY.md S1, pass 2): 8742 is the **Housemate hub** (not the gateway API) — 0.0.0.0 bind is the plugin's designed LAN behavior (`DEFAULT_PORT` in `core/config.py`), HTTPS with self-signed cert, pairing-based device auth (4401/4403 + 6-digit code approval). Firewall shows no open port; external reachability unverified from this host — one-liner provided for Nacho's phone/laptop. Bind left unchanged.

### D12 — Telemetry: hold deletion, verify first
Investigation complete (SECURITY.md S2, pass 2): `hermes_otel_live.db` confirmed **dormant** (no process holds it, files dated Dec 23, 2,032 events, avg 248 KB payload, no backup, no retention policy). Active store is `hermes_otel_local.db` (128k events, current) running at `content_capture=full` (plugin default, no override). Recommendation stands: `content_capture: preview` (reversible, clips prompts to 1,200 chars). Deletion of live.db on hold pending Nacho's explicit go.

### D13 — Voice: Piper stays production default
Kokoro bf_emma/bf_alice remain candidates for higher fidelity after listening; samples preserved at `/var/srv/data/ai/tts-bench/out/`. No production voice change made.

### Acceptance rule (restated by Nacho)
Do not mark the mission COMPLETE because the board is tidy. The two GPU benchmarks (MTP + adapted-model) remain mandatory acceptance gates; parent kanban stays open until they complete or are explicitly deferred.
