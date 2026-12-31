# Jarvis Evolution 2026-12-30 — Final Report (Round 2)

Orchestrator: default Hermes profile. Kanban: `t_2e5f981f` (parent OPEN — GPU gate) + completed children. Decisions: `DECISIONS.md` (D1–D13). Security: `SECURITY.md` (pass 2). Runbook: `GPU_RUNBOOK.md`.

**Mission status: PARTIAL — GPU window CLOSED 2026-12-30; compression/E2E/acceptance PASS; 24 h soak RUNNING (started 2026-12-30T23:25:41 MST / 2026-12-31T06:25:41Z)** (both benchmarks recorded; production restored and harness 7/7). Non-GPU controller work passed; the soak completion and final full gate remain PENDING.

## Status board

| # | Workstream | Status | Evidence |
|---|-----------|--------|----------|
| 1 | Baseline verification | PASS | q4xl-8082 healthy, Agent Zero up, 636G free, kanban empty→created |
| 2 | Architecture decisions (D1–D13) | PASS | `DECISIONS.md` |
| 3 | Security review | PASS (S1/S2 investigated per user; no changes made) | `SECURITY.md` pass 2 |
| 4 | Tool-reliability harness | PASS 7/7 | `evidence/tool-reliability-20261230T162201Z.json` |
| 5 | Memory dedupe | PASS | plugins disabled, dead MCP removed, built-in single path; backup `config.yaml.bak-evolution-20261230` |
| 6 | Isolated MTP benchmark | PASS (run d: 7.434 t/s vs baseline 5.753 t/s, +29.2%; earlier pair +12.6%; 137/234 draft accepted) | `REPORT-GPU-WINDOW-20261230.md`, `evidence/mtp-run-20261230d.log` |
| 7 | Hermes-adapted model | PASS (7/7 harness with `--gpus all`; first CPU-only attempt discarded as invalid) | `evidence/adapted-harness.log`, `REPORT-GPU-WINDOW-20261230.md` |
| 8 | Voice benchmark | PASS (3/3 voices); Piper kept as default per D13 | `voice-benchmark.md`, wavs in `/var/srv/data/ai/tts-bench/out/` |
| 9 | CUA matrix | PASS (10 pass / 0 fail / 1 blocked) | `cua-matrix.md`, captures in `/var/srv/data/ai/cua-matrix/` |
| 10 | Final report | PASS (this file, round 3 — window results added) | `FINAL_REPORT.md` |

## GPU window execution — 2026-12-30

- Production `q4xl-8082` stopped and restarted (original unmodified container); cold load ~9.5 min; `CONFIG_MATCH` vs the saved snapshot; `/health` 200; `ACCEPTANCE-OK` completion (`finish_reason: stop`); GPU0 6936 MiB / GPU1 9148 MiB; 8083 200; agent-zero Up; 8742/5080 listening.
- MTP: 7.434 t/s (34.30 s) vs 5.753 t/s (44.32 s), +29.2%; 137/234 draft tokens accepted (58.5%). Earlier pair: 6.968 vs 6.192 t/s (+12.6%), same acceptance. Run-to-run variance ~±0.5 t/s; report the range.
- Adapted model: first attempt CPU-only (0.51 t/s, no device mappings) — invalid and discarded; with `--gpus all` GPU0 6.7 GB / GPU1 7.8 GB and harness 7/7 PASS.
- Production harness post-restart: 7/7 PASS, 0 FAIL, 0 ERROR.
- Script defects fixed in the isolated benches (entrypoint arg, `label=disable`, `/health` warmup, `/metrics` 501, adapted `--gpus all`). No production settings, model, or container config changed. Background runner terminated both bench scripts early (~4 min); remaining cases were executed manually against the live containers, and run d's baseline was captured manually from the orphaned container with identical flags.
- Full details, evidence index, and deviations: `REPORT-GPU-WINDOW-20261230.md`; runbook record: `GPU_RUNBOOK.md` §6.

## Key outcomes so far

1. **Tool reliability measured for the first time**: production Qwen4-35B-A3B Q4_K_XL passed 7/7 harness cases (tool selection 2/2, argument correctness 3/3, honest no-tool 2/2) at temperature 0. Observed latencies 18–132 s (production shared with active session; not a pure benchmark).
2. **Memory architecture resolved**: the "duplication" was worse than reported — neither plugin was an active provider, and the Honcho MCP path was fully broken (invalid API key + missing workspace ID → zero recall delivered). Now: single built-in path, dead wiring removed, rollback documented.
3. **Stale container adjudicated**: `qwen4-8081` retained — it is the documented OpenJarvis rollout, still referenced by OpenJarvis config, exited cleanly, zero runtime cost.
4. **Production untouched**: model, flags, endpoints, Agent Zero, mission controller (previous AFK mission's supervisor) all preserved.
5. **Voice benchmark (CPU-only, delegate)**: all three voices PASS on the fixed test script. Piper lessac-medium RTF 0.044 (0.44 s for 10 s audio); Kokoro bf_emma RTF 0.949, bf_alice RTF 0.918 (24 kHz, ~11.4 s for 12 s audio). Kokoro is ~20x slower than Piper on CPU but higher fidelity/sample rate — quality preference requires user listening (wavs preserved). License note: Piper lessac voice is non-OSS (LESSAC Blizzard 2013, UoE/CSTR materials license); Kokoro is Apache 2.0 throughout.
6. **CUA matrix (delegate, light-touch)**: 10 PASS / 0 FAIL / 1 BLOCKED on cua-driver 0.88.0 + KWin 6.8.4 Wayland. Window discovery, desktop + per-window capture, AT-SPI, doctor/health all work; minimized windows correctly refused. BLOCKED: input delivery (clicks/keys) — KDE Wayland portal input is foreground-focus-only, no virtual pointer, upstream issue trycua/cua#3506. Caveats: KDE/KWin support is Experimental upstream; helper .so is ABI-bound to KWin 6.8.4 (KWin upgrades need helper rebuild). No persistent side effects.

## User decisions — Round 2 (2026-12-30, recorded in DECISIONS.md D10–D13)

| Item | Decision | Action taken |
|---|---|---|
| GPU window | **Not authorized yet** — stage everything first | `GPU_RUNBOOK.md` written (preflight, exact commands, expected outputs, rollback, post-restart acceptance); both bench scripts rewritten podman-based (production runs `/app/llama-server` inside container `q4xl-8082` — no host binary exists) and abort if production is still running |
| 0.0.0.0:8742 | **Investigate, don't rebind** | Done: it's the **Housemate hub** (not gateway API) — designed LAN bind, HTTPS self-signed, pairing-based device auth. Bind unchanged. External-reachability one-liner provided for a phone/laptop test |
| `hermes_otel_live.db` | **Don't delete yet — verify first** | Done: confirmed dormant (no process holds it, files dated Dec 23, 2,032 events, avg 248 KB payload, no backup, no retention policy). `content_capture` runs at plugin default `full` → recommend `preview` (reversible). Deletion stays on hold |
| Voice | **Keep Piper as production default** | Recorded (D13). Kokoro stays a candidate after listening; samples preserved |

## What still gates mission COMPLETE

0. ~~Final preflight~~ **DONE 2026-12-30 (independent pass):** disk forensics, production snapshot, rollback spec, real abort tests, harness infra/FAIL distinction — all verified, see `GPU_RUNBOOK.md` §0b.
1. ~~GPU maintenance window~~ **DONE 2026-12-30:** both benchmarks recorded (MTP 7.434 vs 5.753 t/s, +29.2%, 137/234 draft accepted; adapted 7/7 harness with `--gpus all`), production restarted and verified (`CONFIG_MATCH`, `ACCEPTANCE-OK`, harness 7/7). See `REPORT-GPU-WINDOW-20261230.md`.
2. **24 h soak** — RUNNING: started 2026-12-30T23:25:41 MST / 2026-12-31T06:25:41Z, ends 2026-12-31T23:25:41 MST / 2027-01-01T06:25:41Z. Monitor `evidence/soak_monitor.py`, systemd user unit `jarvis-soak-20261231`, partial report `/var/srv/data/ai/jarvis/afk-mission/soak-report.json` (`completed:false`). Last check: requests incrementing, 0 errors, slot healthy. Completion criteria: 24 h single-slot representative workload, success rate, latency distribution, decode/prefill t/s, VRAM/RAM/CPU, context behavior, memory growth, stuck processes, log errors. Final report only after 24 h; controller gate PENDING until then.
3. Broader acceptance domains — DONE for the controller suite: `acceptance_runner.py` overall PASS at 2026-12-31T06:25:02Z (profiles, skills, delegation, Agent Zero, computer use, memory, multistep, security, long-context ladder; no failures/limitations); E2E report overall PASS with all four tests PASS (Agent Zero task execution, delegation, Hermes task execution, computer use); compression PASS at 06:13:53Z. RAG/voice/scheduling/coding/debugging were previously passed and are not explicitly re-run by the suite (not all post-window re-runs).
4. *(Optional, user-side)* `content_capture: preview` approval — reversible config change.
5. *(Optional, user-side)* external 8742 reachability test from another LAN device.

## Mission controller note

The existing `jarvis-mission.service` supervisor belongs to the previous AFK validation mission (state: INITIAL_AUDIT loop) and was intentionally **not modified** — hijacking its state would corrupt that mission. This evolution mission is tracked in Kanban (`t_2e5f981f`) and this report; the GPU gate is satisfied, so the parent remains OPEN only for soak completion and the final full gate; the 24 h soak is RUNNING (unit `jarvis-soak-20261231`, 2026-12-31T06:25:41Z → 2027-01-01T06:25:41Z, partial report `completed:false`), and compression/E2E/acceptance reports are fresh PASS (a dedicated controller can be spawned later if the user wants one).