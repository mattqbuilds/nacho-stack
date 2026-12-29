# 5. Recommended Target Architecture, 6. Roadmap, 7. Benchmark Configurations, 8. Safe Implementation, 9. Acceptance, 10. Evidence Status

This file covers deliverables 5–10. Exact commands/flags are in [`BENCHMARK_MATRIX.md`](BENCHMARK_MATRIX.md); measured data is in [`02-bottleneck-and-research.md`](02-bottleneck-and-research.md) and [`02b-research-and-comparison.md`](02b-research-and-comparison.md); the current live state is in [`01-current-assessment.md`](01-current-assessment.md).

## 5. Recommended target architecture

### 5.1 Design principles

1. **One primary inference at a time.** The host cannot run two 36 GB-class working sets comfortably. Use a switchable profile (Q4_K_XL precision/131K vs Strata Compact speed/128K), not simultaneous resident models. A maintenance window / exclusive start is the only safe way to compare.
2. **Hermes plans, routes, verifies; Agent Zero executes.** No duplicate model calls or duplicate tool loops for the same prompt. Agent Zero is a sandbox executor, not a second orchestrator.
3. **Keep the 4-bit floor and the context requirement.** Q4_K_XL averages 5.14 bpw; any candidate must be tensor-audited and stay ≥4-bit average. Do not silently lower 131K/128K; test 64K only as a labelled comparison.
4. **Make every change reversible.** Snapshot, backup, maintenance window, smoke, canary, rollback <5 min. Keep the old container/profile intact and startable.
5. **Measure task success, not just tok/s.** A speed win that lowers tool accuracy, compression recall, or multi-step completion is a regression. Synthetic throughput and agentic tasks are separate tracks.
6. **No Docker over Podman, no GPU pooling, no cloud LLM, no competing primary server without a justified, tested reason.** The 3060 Ti is co-allocated with the current Q4_K_XL; it is not a free second card. Desktop/display remains on it.

### 5.2 Target topology

```text
User / Hermes gateway :8742
  └─ Hermes v1.1.1: primary orchestrator
       ├─ specialist profiles: research / engineer / sysops / librarian / browser
       │    (proposed/mapped; delegation default fail-closed; profile_routes not applied)
       ├─ Agent Zero v2.16 :5080: bounded executor
       │    (isolated browser/terminal/file; no duplicate model loop; access revoked per task)
       ├─ memory / durable state: Obsidian + FTS5/SQLite + task journal + handoffs
       ├─ tools / MCP / computer use: scoped per task, audited, allowlisted, revocable
       └─ local inference :8082 — raw llama.cpp 1.2.0-dev, Qwen4-35B-A3B Q4_K_XL, 131,072 configured
            (current primary; 5.14 bpw; single slot; both GPUs split)
  Strata 0.2.37: installed, runtime stopped — historical/candidate only, not the current primary.
```

This is the current runtime. The specialist profiles are proposed/mapped, not all active; delegation is default fail-closed. Strata is not a parallel component; it is a historical/candidate alternative until a validated replacement run exists. The current inference is the `:8082` Q4_K_XL branch.

**GPU policy:** GPU1 (3060 12 GB) is the primary inference card; GPU0 (3060 Ti 8 GB) is desktop/compositor plus the current Q4_K_XL split and optional execution/VLM. The current Q4_K_XL uses both cards; that is a deliberate exception for the 36.2 GB model, not a pool. Do not pool the cards as one VRAM allocator. Do not reassign GPU0 to a 2-card QEngine/Betelgeuse experiment without a desktop-stutter and Podman/native test.

**Memory budget (switch profiles, not simultaneous):**

| Profile | GPU | Host pinned/working set | KV/conversation | Headroom notes |
|---|---|---|---|---|
| Q4_K_XL :8082 | ~13.9 GB weights/compute + 5.846 GiB MoE cache | 21,240 MiB pinned expert/PLE; process RSS ~23.9 GB | 131K cap, elastic actual; KV q8_0 | ~19 GiB host available with other workloads; 21.24 GB CPU is the dominant set |
| Strata Compact (historical) | ~11.2 GB on 3060 + desktop Ti | ~20 GiB pinned/expert working set | 13,056 MiB conversation cache + ~1.5 GiB KV | ~24 GiB available with :8081 stopped; tight with :8081 running |
| Both simultaneously | Not recommended / likely OOM | >40 GB working set | Two caches | Do not run; use exclusive switch |

**Hermes/Agent Zero responsibilities:** Hermes is the primary entry, planner/router, memory/skills, tool selection, scheduling, final verification, and user-facing turn. Agent Zero is the isolated executor for browser/terminal/file/multi-step sandbox work. Send a task packet with constraints, output contract, verifier, and timeouts; accept structured results; revoke host access/computer use after the task. Do not run a second full agent loop on the same prompt. If delegation is used, measure model calls/tokens/latency; a simple task should not pay for planner + executor + verifier.

**Jarvis capabilities:**

- **Voice:** Piper TTS (CPU) is the output base. Add faster-whisper (small/base, int8, CPU) + Silero VAD (512-sample/16 kHz frames) with push-to-talk first; barge-in/always-on later. Measure WER, TTFA, interruption latency, false triggers, CPU. Do not put STT/TTS on GPU1; GPU0 is display/inference. The live STT/VAD gap is pre-existing; the physical mic is present but the user-voice path is unverified.
- **Vision/screen:** CPU/OCR (Tesseract) for text-heavy screens; Strata/llama.cpp CPU vision for occasional screenshots/document understanding. Continuous screen understanding is not a CPU path; a small VLM on GPU0 only with a hard VRAM/CPU budget and desktop-impact test. Do not co-locate a continuous VLM with the 12 GB primary.
- **Computer-use/browser/terminal:** Agent Zero/Playwright for browser; Hermes terminal/file for local operations; snapshots/allowlists/approvals for destructive actions; action budgets; dry-run; audit log; rollback. Separate planning from execution; require verification before “done.”
- **Large-repo intelligence:** retrieval before context stuffing; task journal; skills for procedures; repository maps/ripgrep; do not stuff entire repos into 131K. Measure recall/precision and tokens/task.
- **Persistent memory/Obsidian:** Obsidian vault at `/var/home/nacho/Desktop/Mariner` as human-readable memory; FTS5/SQLite or similar for retrieval; task journal (JSONL/SQLite) for state/checkpoints; handoff summaries at task boundaries; no vector DB until measured need.
- **System monitoring/self-diagnostics:** `nvidia-smi` (VRAM/util/clocks/power/temp), engine log metrics (decode/prefill/acceptance/cache hit), RAM/available, disk, systemd timers. Alerts: VRAM >95%, decode <X for a sustained window, compression failure, KV trim/grow anomalies, process restarts, RAM headroom <8 GiB.
- **Scheduled/proactive:** systemd timers for infrastructure checks, logs, backups, memory sweeps, benchmark windows; Hermes cronjob for agentic reminders. No autonomous outward actions; explicit triggers, quiet hours, action budgets.
- **Safe autonomous execution/recovery:** filesystem snapshots before writes/edits/terminal; Hermes tool checkpoints; task journal with idempotent resume; kill/restart drills; rollback <5 min; no destructive actions without approval; verify with tests/hashes/schema, not model self-report.

### 5.3 Concrete recommendations (ranked)

1. **Keep Q4_K_XL on `:8082` as the precision/131K primary**; treat Strata Compact as the speed/quality-challenger profile. Do not revert on speed alone.
2. **Snapshot and reconcile docs** to the live Q4_K_XL topology (this phase). Correct README/Phase 2/Phase 3 references to Strata/GPU0-desktop; label Strata/`:8081` as historical/alternatives.
3. **A/B the MoE cache/PLE/offload axes** in an approved maintenance window: `--moe-cache-cpu-share` 0.25/0.50/1.00; remove `-cmoe`; remove `-ot .ple_.*=CPU`; KV q4_0 vs q8_0; split-mode row vs layer; threads 6/8/12; MTP n-max 1/3/off. One variable at a time, 3 reps, cold/warm, unique nonces, task suite.
4. **Run the Strata Compact vs Q4_K_XL task-quality A/B** on the same 10-task suite. If Compact wins on task success at acceptable latency/VRAM/RAM, promote it as the interactive profile; if Q4_K_XL wins on quality/131K, keep it and tune. Document the negative result either way.
5. **Fix Hermes compression/tooling/memory:** verify an automatic compression commit via the gateway/TUI or an Hermes update; test 0.65/0.70/0.75 with a correctness suite; resolve the 125,000 vs 49,152 threshold inconsistency; trim toolsets per session with measurements; add Obsidian/FTS5 retrieval and a task journal; add deterministic verifiers and skills regression tests.
6. **Add STT/VAD push-to-talk** (faster-whisper small/base int8 + Silero VAD), measure WER/TTFA/false triggers/CPU; defer barge-in/always-on. Keep Piper TTS.
7. **Add Agent Zero boot persistence** (quadlet/version pin/memory cap) and a `jarvis-up.sh`/health check for the Q4_K_XL container and Strata; do not start two inference services.
8. **Soak/regression/rollback drill:** 24–72 h mixed load, 8–24 h sessions with compression/trim/grow, 100-task regression, long-doc QA, coding tasks, tool-call accuracy, interrupted-task recovery, VRAM/RAM drift, crash/restart. Then canary/promote only with measured task success.
9. **Revisit QEngine/Betelgeuse/RustingStrata** only with a specific acceptance criterion (2-card AI policy, 512K, or a throughput plateau) and an exact-host A/B. Do not make them the default.
10. **Do not** Docker over Podman, pool GPUs, go below 4-bit average, silently downgrade context, create a competing primary server, or claim unverified results.

## 6. Prioritized optimization roadmap

**Phase 0 — Reconcile, snapshot, isolate (no production change).** Update docs to live Q4_K_XL; snapshot container image digest/cmdline/env, `/v1/models`, GPU/RAM/disk, configs/logs, and record SHA-256; decide `:8081`/`:8080`/Strata policy (stop/isolate); build the harness/task suite; verify rollback commands with mocks. **Acceptance:** docs/live consistent; backups verified; `:8081` isolated/stopped; harness smoke passes; no production change.

**Phase 1 — Q4_K_XL A/B (maintenance window, one variable at a time).** Baseline = live 8082. Variants: `--moe-cache-cpu-share` 0.25/0.50/1.00; `-cmoe` off; `-ot .ple_.*=CPU` removed; KV `q4_0` vs `q8_0`; `--split-mode row` vs `layer`; threads 6/8/12; MTP n-max 1/3/off; `-ub` 1024/2048/4096; `--parallel 2` (aggregate only, not interactive). Use 3 reps for screens, 4 for decision cells; cold/warm; unique nonces; 1k/8k/32k/64k/128k prompts; 256/1024 output; temp 0; VRAM/RAM sampling; task suite. **Acceptance:** no task-quality regression; ≥5% median paired decode gain or ≥10% TTFT gain for 1k–8k interactive prompts; VRAM ≤95%; RAM headroom ≥8 GiB; rollback <5 min; every decision case passes. If no factor clears, keep the baseline and document why. **Rollback:** stop candidate; start old container/profile; verify `/v1/models`, health, 10 smoke requests, one real task.

**Phase 2 — Strata Compact vs Q4_K_XL task-quality A/B.** Same prompts/tools/tasks; name runner/pack/quant/context; measure task success, tool accuracy, compression recall, latency, VRAM/RAM, model calls. Do not compare tok/s alone. **Acceptance:** Compact wins on task success at acceptable latency and passes the same gates; otherwise keep Q4_K_XL and document the negative result. If Compact wins, switch the interactive profile with backup/rollback and a 30-min canary; keep the old profile/process for instant rollback.

**Phase 3 — Hermes architecture (tools, context, memory, skills, delegation).** Trim toolsets per session with measurements; compression correctness suite; Obsidian/FTS5/task journal; skills with regression tests; delegation routing (default fail-closed; profile_routes only after a dev-profile gate); durable tasks/checkpoints; verification; self-improving skills with promotion criteria. **Acceptance:** tool accuracy ≥95%; compression key-fact recall ≥95%; no lost user/tool turns; ≥10% prompt/token reduction or measurable TTFT gain; no extra model calls for simple tasks; recovery 100% in drills. Revert config/feature if a gate fails.

**Phase 4 — Jarvis capabilities (voice, vision, computer-use, scheduled).** STT/VAD push-to-talk; vision/OCR; computer-use safety/browser/terminal separation; monitoring; scheduled jobs. **Acceptance:** end-to-end voice works; interruption/WER/TTFA targets; computer-use success ≥ target with zero destructive-action incidents; scheduling fires reliably; logs/audit complete; desktop-impact check for any GPU0 vision work. Disable the capability if a gate fails; keep fallback.

**Phase 5 — Soak/regression/rollback drill + promotion decision.** 24–72 h soak, 8–24 h sessions, 100-task regression, long-doc QA, coding, tool accuracy, recovery, VRAM/RAM drift, crash/restart, rollback drill. **Acceptance:** no crashes/leaks; task success ≥ baseline; compression correctness ≥ threshold; recovery 100%; rollback <5 min; no silent context/quality downgrade. Promote only if Phases 1/2/4 pass and the change is justified by measured task success; otherwise keep the baseline and record the negative result. If promoting, 30-min canary + 24 h observation; update docs/GIT_STATUS; keep the old profile/process.

**Priority order:** (1) reconcile/snapshot, (2) MoE cache/PLE/offload A/B, (3) Strata-vs-Q4 task-quality decision, (4) Hermes compression/tools/memory, (5) STT/VAD, (6) Agent Zero/boot persistence, (7) soak/promotion. Exotic engine swaps last. Do not run `:8081` and `:8082` benchmarks concurrently; do not run both LLMs on the 3060 simultaneously.

## 7. Exact hardware-specific benchmark configurations (summary)

Full commands and the matrix are in [`BENCHMARK_MATRIX.md`](BENCHMARK_MATRIX.md). The key baselines:

**Current `:8082` Q4_K_XL (live):**

```
/app/llama-server -m /models/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf \
  --host 0.0.0.0 --port 8082 --jinja \
  -ngl 99 -cmoe -ot .ple_.*=CPU --moe-cache-fit \
  --split-mode layer --ctx-size 131072 --parallel 1 --kv-unified \
  -fa on -ctk q8_0 -ctv q8_0 \
  --spec-type draft-mtp --spec-draft-n-max 2 \
  --cache-reuse 256 --threads 12 --no-webui
```

Note: `--cache-reuse 256` is disabled by the engine for this context; do not count it as a knobs. The engine resolves `--moe-cache-fit` to `--moe-cache-mib 5846 --moe-cache-cpu-share 0.00 -lm none -t 12 -tb 12 -ub 2048`.

**A/B axes (exact overrides in `BENCHMARK_MATRIX.md`):**

| Axis | Baseline | Variants | Why |
|---|---|---|---|
| MoE cache CPU share | 0.00 (from `--moe-cache-fit`) | 0.25 / 0.50 / 1.00 | Log says a nonzero share may be faster; tests CPU-vs-GPU miss handling |
| `-cmoe` | set (all MoE CPU) | remove / keep | Tests whether the engine's MoE cache path wants MoE on GPU with CPU fallback |
| PLE offload | `-ot .ple_.*=CPU` | remove / keep | Tests the 11.52 GB IQ4_NL engram placement |
| KV quant | `-ctk/-ctv q8_0` | q4_0 / k8v4 if supported | Frees VRAM for the cache/experts; needs long-context/quality validation |
| Split mode | `layer` | `row` / asymmetric override | Tests PCIe/layer balance across 12 GB + 8 GB |
| Threads | 12 (`-t/-tb`) | 6 / 8 / 12 | CPU expert compute; 12 logical / 6 physical |
| MTP n-max | 2 | 1 / 3 / off | Net acceptance/verification tradeoff |
| Ubatch | 2048 | 1024 / 4096 | Prefill/TTFT/memory; decode mostly unchanged |
| Slots | 1 | 2 (aggregate only) | Multi-agent aggregate; not interactive |

**Historical `:8081` IQ4_XS baseline:**

```
llama-server -m /models/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf \
  --host 0.0.0.0 --port 8081 --jinja \
  -ngl 99 -cmoe -ot .ple_.*=CPU --moe-cache-fit \
  --ctx-size 65536 --parallel 2 --kv-unified \
  -fa on -ctk q8_0 -ctv q8_0 \
  --spec-type draft-mtp --spec-draft-n-max 2 \
  --cache-reuse 256 --threads 10 --no-webui
```

The 2-slot/20K/full row is the 2.76–4.24 / ~416 source. Keep `:8081` isolated; do not benchmark it concurrently with `:8082`.

**Historical Strata Compact baseline:** the launch JSON args (pack/native/PLE/expert profile/`--ple-io direct`/`--expert-cache auto`/`--kv-grow`/`--prefill 4096`/`--kv int8`/`--vision`/`--spec 2`/`--max-context 65536`/`--conversation-cache-mib 13056`) with the runtime correction to spec 3/131,072/13,056. A/B spec 2/3/4, pool workers 4/5/6, `pcie-frac` 0.25/0.55/1.0, prefill 2048/4096/8192, KV int8 vs k8v4, context 64K vs 128K (labelled, not a silent downgrade).

**Harness rules:** unique nonce for cold; separate warm; 3 reps (4 for decision cells); temp 0; `max_tokens` 256 for throughput, 1024 for quality; 1k/8k/32k/64k/128k prompts; both short and long document QA; parse server timings, not log watermarks; check `truncated=0`/task release; sample VRAM/RAM/peak; record exact cmdline/image/engine/version; do not send inference while the slot is busy; stop isolated processes and verify ports/VRAM free before the next; restore production and verify checksums/model mtimes. Synthetic throughput is not agentic task success.

**Task suite (deterministic verifiers):** code repair (failing test → patch → tests pass), repo search (3+ files/rg, citations), file edit (patch/format/lint/tests/diff), terminal sandbox operation (exit state, no destructive actions), browser form/extract (DOM/result), long-doc QA (32K/64K/128K key facts/citations), memory recall after compression (fact), compression correctness (key facts/tool pairing/no lost turns), interrupted-task recovery (kill mid-task, resume, idempotent completion), multi-step delegation (Hermes → Agent Zero → verification; no duplicate model calls). Targets: tool accuracy ≥95%, multi-step completion ≥90%, compression key-fact recall ≥95%, no lost user/tool turns, recovery 100% in drills, coding tasks pass their verifiers, long-session stability no leaks/crashes. Adjust only with a written baseline, never to accept a regression.

**Metrics:** TTFT (request → first output token, cold/warm, reasoning separately if applicable); prefill tok/s (prompt tokens / prompt-eval time; aggregate for multi-slot); decode tok/s (output tokens / generation time; per-slot and aggregate); MTP acceptance (accepted/draft, per-round distribution); VRAM/RAM peak/free/headroom; task success (verifier pass, not self-report); token cost (prompt+completion and model calls per task); p50/p95 and paired deltas.

## 8. Safe implementation plan, backups, and rollback

### 8.1 Principles

- No production changes during research. `:8082`/`:8080`/`:445`/`:8742`/DP-3/4 are hands-off except an approved maintenance window/shadow. Keep the current deployment, backups, model assets, configs, and working services.
- Every change has a backup, a canary/shadow (where the hardware allows), a test, and a rollback. Do not replace working components without evidence. Do not create a competing primary inference server.
- Preserve model assets, configs, backups, and the Git workflow: validate, review, scan, commit, push, verify remote state, update `GIT_STATUS.md`.
- No Docker over Podman. No GPU pooling. No cloud LLM. No 4-bit floor violation. No silent context downgrade. No claim without verification.

### 8.2 Pre-change inventory / backups

1. Record: `podman inspect q4xl-8082` (image digest, cmdline, env, mounts, restart policy), `/v1/models`, `/props`/slots if available, `nvidia-smi --query-gpu=...`, `free -g`, `df -h`, container start time, log size/hash, and the exact log tail. Record Hermes config values (redacting secrets), Strata profile/runtime state, Agent Zero container inspect, and firewall/port state.
2. Back up under `/var/srv/data/backups/jarvis-2026-12-29/` (or the repo `backups/` if not runtime state): container inspect JSON, launch JSONs, Hermes config/env (redacted copies for the repo), systemd units, service.json, current logs (or log offsets/hashes), and a manifest with SHA-256. Keep model weights/packs/caches untouched.
3. Git: branch off `main` (e.g., `docs/jarvis-phase5`), commit only intended docs/scripts, `git diff --check`, review, secret scan, commit, push, verify `origin/main`, update `GIT_STATUS.md`. Do not commit runtime state/model weights/keys. Leave pre-existing untracked acceptance files alone unless the user asks to clean them.
4. Test the rollback path first: exact stop/start commands for the incumbent and candidate; confirm the port/VRAM free when the candidate stops; verify the old container can start and serve. A listening port is not a loaded model; use a real completion with a generous output budget and check the loaded model id/context/VRAM.

### 8.3 Maintenance window / canary / promotion

- **Shadow limitation:** the 12 GB card is ~9.3 GB used (2.7 GB free) and the 8 GB Ti ~4.6 GB used (3.4 GB free). A second full 36.2 GB model cannot fit. A “shadow” on the same GPUs is not feasible for a full Q4_K_XL/Strata model. Use an approved maintenance window with `:8082` stopped, or a smaller/CPU-only proxy for harness validation. Do not stop a single-slot service without an approved window; the skill’s teardown guard must be hard-tested with mocks first.
- **Window:** stop `:8082` (`podman stop -t 30 q4xl-8082`), verify the port/VRAM are free, start the candidate on `:8082` with the exact flags, wait for `model loaded`/generation readiness (not just a listening port), run the smoke (short + 16K + long output + one real task), then the matrix/task suite. Keep the old container intact; start it for rollback. If comparing Strata, stop Q4_K_XL and start the Strata profile with owner/instance guards; verify `/v1/models`, VRAM, 10 smoke requests, one real task.
- **Canary:** if approved, point Hermes at the candidate for 30 min / a fixed task set while keeping the old profile ready. Monitor errors, latency, tool success, compression, VRAM/RAM, restarts. Promote only if the canary passes. For Hermes, restore the config backup and restart if needed; for `:8081`, stop/start the old container; for OS, `rpm-ostree rollback` only if the OS itself changed.
- **Promotion:** only after Phases 1/2/4 pass and the change is justified by measured task success, not just tok/s. Update docs/GIT_STATUS, run a 30-min canary, then 24 h observation. Keep the old profile/process for instant rollback.

### 8.4 Rollback (target <5 min)

1. Stop the candidate/new runtime; verify the port/VRAM free.
2. Start the old container/profile with its recorded cmdline/config; for Strata use `strata runtime start/stop --profile ... --if-owner-id/--if-instance-id` guards; for Hermes restore the backed-up config and restart the gateway/unit if needed.
3. Verify: `/v1/models` id/context/status, a real completion with non-empty content, 10 smoke requests, one real task, GPU placement/VRAM, RAM/disk, and no orphan processes/containers.
4. If the candidate cannot be verified, roll back and report the blocker; never finish with production down. Keep logs and the exact diff for the postmortem.

**Blast radius:** GPU1 for primary; GPU0 for display/optional execution/vision with a strict budget; no GPU pooling. `:8082` hands-off except the approved window; `:8081`/`:8080`/`:445`/`:8742`/DP-3/4 untouched. Do not run `:8081` and `:8082` benchmarks concurrently; do not run both LLMs on the 3060. Do not delete models/caches/configs/backups; do not overwrite production configs; do not add a port/manager unit without the recorded command/model.

## 9. Acceptance criteria for every phase

| Phase | Pass criteria | Fail action | Evidence |
|---|---|---|---|
| 0 Reconcile | Docs/live consistent; backups verified; `:8081` isolated/stopped; harness smoke passes; rollback commands validated | Stop and fix; no A/B | Diff, hashes, health, harness log, mock teardown test |
| 1 Q4_K_XL A/B | No task-quality regression; ≥5% median paired decode gain or ≥10% TTFT gain for 1k–8k; VRAM ≤95%; RAM headroom ≥8 GiB; rollback <5 min; every decision case passes | Keep baseline; document negative | 3 reps (4 decision), p50/p95, task suite, logs, per-row TTFT/decode/draft accept/reject |
| 2 Strata vs Q4 | Compact wins on task success at acceptable latency and passes the same gates, or Q4_K_XL wins/keeps; no silent quality downgrade | Keep incumbent; document | Same task suite, runner/pack/quant labels, canary report |
| 3 Hermes | Tool accuracy ≥95%; compression key-fact recall ≥95%; no lost user/tool turns; ≥10% token/TTFT gain or measured benefit; no duplicate calls; recovery 100% | Revert config/feature | Task suite, token logs, compression checks, recovery report |
| 3b Agent Zero/boot | Quadlet/version pin/memory cap; boot/restart test; host access off/revoked; no duplicate model calls | Disable the change; keep fallback | Container inspect, boot/restart log, access audit |
| 4 Jarvis | End-to-end voice/vision/computer-use/scheduled work; interruption/WER/TTFA targets; safety incidents 0; scheduling reliable; desktop-impact check | Disable the capability; keep fallback | Functional tests, audit log, desktop-impact check |
| 5 Soak/promotion | 24–72 h no crashes/leaks; 8–24 h sessions stable; task success ≥ baseline; recovery 100%; rollback <5 min; all above + measured task-success justification + canary/observation | Roll back; extend soak; keep old | Logs, metrics, recovery report, canary report, GIT_STATUS, remote verify |

**Decision gate (from the serving skill):** use 4 reps for decision cells when the choice matters; 2 is a screen, not a decision. Separate decision cases (actual user workload) from exploratory cases (generic 8k/16k); exploratory cases are reported but never promotion-eligible. Compare paired per-rep deltas, not medians alone. Require every decision case to pass: median paired decode gain ≥5%; at least 3/4 reps positive (>0.5 tok/s); no TTFT regression >5% (allow a >0.10 s absolute escape hatch only for ~0 s TTFT reps); no total regression >2%; and lower per-rep decode CV than the incumbent. A few positive reps or a mixed/tie-heavy sign split is noise: stop that axis and investigate the mechanism. A null result is a finding: keep production, report it, and move to the engine/architecture fix rather than re-running another matrix hoping for a winner. Require per-row TTFT, decode tok/s, and draft accept/reject counts—not just total time; a total-time win with a TTFT regression is not a pass.

**Context ladder:** a rung is clean only when the prompt is tokenizer-sized, the prefill is genuinely cold (unique nonce), the requested `max_tokens` was honored, the server task released with `truncated=0`, and memory/errors/content checks are acceptable. Otherwise `INVALID`/`UNVERIFIED`; do not advance or overwrite a prior valid result. Run the next rung only after the current is clean. Report the largest prompt actually run; mark full-cap prefill untested unless approved. Never lower the target, change quantization, or overwrite prior evidence to make a rung pass. Current status: 16K is a historical derived PASS (task 26077; original JSON UNVERIFIED due the stale parser); 32K was blocked by an external task (no inference sent); 64K/96K/128K not started. Do not claim 128K verified.

**Compression correctness:** force compression; verify key facts, tool pairing, no lost user turns, no orphaned tool calls, summary does not grow, protected head/tail preserved. Test 0.65/0.70/0.75 and `threshold_tokens` 49,152; keep `protect_last_n 20`, `min_tail_user_messages 3`, `max_attempts 3`. Note `prepare_ahead: true`, `checkpoint_required false`; enable checkpointing only with a v2-capable memory provider or a tested filesystem/task-journal recovery path. A `would_grow`/`insufficient_messages` abort is not a pass.

**Global non-negotiables:** 4-bit minimum average weight precision; no silent context downgrade; no claim without verification; all experiments reversible; no production changes during research; no Docker over Podman; no GPU pooling; no cloud LLM; no replacement of a working component without a task-quality A/B.

## 10. Verified vs hypothesis vs untested

### Verified on this host / from live config or logs (this phase)

- `:8082` is a raw llama.cpp 1.2.0-dev container (`q4xl-8082`, image digest `61cbaa7b…`, commit `6a72ead81`) with the exact cmdline in §1.2/§7; 131,072 context; 1 slot; both GPUs; `-cmoe`; `-ot .ple_.*=CPU`; `--moe-cache-fit` -> 5,846 MiB / 0.00 CPU share / `-lm none` / 12 threads / `-ub 2048`; q8_0 KV; FA on; MTP n-max 2; `--cache-reuse` disabled.
- Model metadata: 56,376,690,560 params; 36,228,357,632 bytes; `Q4_K - Medium`; 5.14 bpw average; 911 tensors / 70 metadata keys; shards 24.719 GB + 11.520 GB; public architecture 35B core / 3B active / 256 experts / ~20.5B PLE / ~2B MTP / 40 layers / 1M trained context.
- Live log: 240 unique tasks, 231 completed with final eval, 185 with ≥100 output tokens; decode median 21.68 (p90 34.14, mean 23.60, min 13.58, max 42.60) for long outputs; prefill median 387.67 (p90 462.93, mean 385.82, min 180.87, max 718.89) for prompts ≥1,000; MTP acceptance median 0.75 (p90 0.90, min 0.47, max 0.98) for long outputs.
- Historical records: 16K 702.00 prefill / 18.41 decode (31 tokens) / 26.606 s wall; 9.3K 624.10 / 26.50 / 16.55 s; 50K task 241652 19.1 tok/s / 4,290 output / 0.70981; 11,499/8,971 26.3 / 0.85172; 11,259/7,632 24.4 / 0.93513; 2,414/2,650 22.1 / 0.73716; 13,521/14,049 41.0 / 0.83460; 12,678 generated/canceled at 49,145 / 25.2 periodic.
- Historical Strata: 489 requests, median decode 74.0 / prefill 1,616.2 / 96% hit / 58–72% MTP / 6,293 slots / 6.97 GiB / 128K / INT8 KV / 13,056 MiB conversation cache / Q4-class pack.
- Historical 8081: 2 slots, 2 × 20,017 prompt, 256 output, prefill 417.9/415.6, decode 2.76/4.24, TTFT 47.90/48.22 s, wall 142.037 s, aggregate ~3.6 tok/s, 4.25 bpw-class, 65K, `-cmoe`/`-ot .ple_.*=CPU`.
- Strata runtime `stopped`; `:8081` exited 37 h; `:8080` free; Agent Zero v2.16 `2b0b3a4` on `:5080`, not quadlet; Hermes v1.1.1 `4f19896848cf`, model Q4_K_XL path, `:8082`, context 125,000, compression 0.75 / 49,152 / 0.20 / protect 20 / min tail 3 / max attempts 3 / checkpoint_required false / prepare_ahead true; 18 toolsets; delegation Default fail-closed; `profile_routes` proposed/not applied.
- Ports/bind: `:8082` loopback via Podman, `:8081` stopped, `:8080` free, `:5080`/`:8742` loopback, `:445` Samba; firewalld running.

### Hypotheses (plausible, not measured here)

- `--moe-cache-cpu-share` 0.25/0.50/1.00 will improve decode/TTFT on this host; the engine log says it “may be faster,” but the best value depends on RAM vs PCIe and is not measured at load.
- Removing `-cmoe` or `-ot .ple_.*=CPU` will move enough weights/cache to improve decode without OOM/quality loss; the 21,240 MiB CPU working set and 5,846 MiB cache make this plausible, but the exact VRAM/CPU tradeoff is untested.
- KV `q4_0`/k8v4 will free enough VRAM to enlarge the MoE cache or allow more GPU residency without a long-context/quality regression; q8_0 is the current baseline.
- `--split-mode row` or an asymmetric layer placement will improve PCIe/layer balance; full 2-card tensor parallel is not feasible for 36.2 GB + KV on 20 GB.
- Threads 6/8/12 and `-ub` 1024/2048/4096 will change prefill/TTFT/CPU utilization; decode is memory-bound, so thread gains may be small.
- MTP n-max 1/3/off will change net tok/s/TTFT; the current median acceptance 0.75 suggests n-max 2 is reasonable, but the optimum is task-dependent.
- Strata Compact will win on task success at acceptable latency/VRAM/RAM in a head-to-head; its historical 74 tok/s is a throughput signal, not a quality result.
- QEngine/Betelgeuse/RustingStrata could be faster on this exact host with the right policy; there is no exact-host data. QEngine 2×12 GB requires GPU0 reassignment/desktop-stutter/Podman validation; Betelgeuse 512K is a feature claim; RustingStrata is a different CPU/RAM/quant.
- STT/VAD push-to-talk can meet latency/accuracy targets; barge-in/always-on need measurement. A small VLM on GPU0 can handle occasional vision without hurting the primary; continuous screen understanding is not a CPU path.
- Dynamic toolsets/compression `prepare_ahead`/kanban can reduce latency/tokens and improve durability; the live compression commit is unverified and the 125,000/49,152 inconsistency needs resolution.

### Untested / no data

- Any A/B of the proposed flags on this host with the exact variants; the matrix is a plan, not results.
- 32K/64K/96K/128K ladder on the current Q4_K_XL (16K historical derived PASS; 32K blocked by an external task; 64K+ not started); full-cap prefill/VRAM at 131K.
- Head-to-head Strata Compact vs Q4_K_XL task quality/agentic success; tool-call accuracy; multi-step completion; compression correctness; recovery after interruption; long-session stability; 24–72 h soak.
- Exact-host QEngine/Betelgeuse/RustingStrata; 2×12 GB QEngine with GPU0 reassignment/desktop-stutter/Podman/native path; 512K/1M contexts.
- End-to-end Jarvis voice/STT/VAD/continuous screen understanding; boot persistence for the Q4_K_XL container/Strata/Agent Zero; dynamic toolsets/token savings; compression commit via the intended runtime path.

### What would change the recommendation

- A paired A/B showing ≥5% median decode gain (or ≥10% TTFT) with no task-quality regression, VRAM ≤95%, RAM headroom ≥8 GiB, and a successful rollback -> promote that axis, update the profile, and rerun the ladder/soak.
- A Strata Compact task-quality win at acceptable latency -> switch the interactive profile with backup/rollback/canary; keep Q4_K_XL as the precision/131K option.
- A null/negative result -> keep the incumbent, document the mechanism, and move to the next axis; do not re-run the same matrix hoping for a winner.
- A VRAM/RAM breach, quality/tool/compression regression, rollback failure, or unverified load -> stop, roll back, and report the blocker; do not promote.
- A new engine with an exact-host task-suite win and a stable soak/rollback story -> revisit, but only with a justified replacement reason and a canary.

## 11. Git/publication workflow (preserved)

1. **Validate:** `python3 -m py_compile` for scripts; `git diff --check`; Markdown link/path check; secret scan (no keys/tokens/model weights/runtime state). The repo is private-first; before any public visibility change, run the sanitization audit.
2. **Review:** stage only intended files (Phase 5 docs, optional harness script, README/TASK_STATE/TODO updates). Leave pre-existing untracked acceptance files alone unless the user asks to clean them. Do not commit `acceptance/strata-baseline-verify/` unless explicitly authorized; it is deliberately untracked per repo policy.
3. **Commit:** content milestone on a branch (or `main` per the repo's recent fast-forward pattern) with a clear message, e.g. `docs: add Jarvis Phase 5 optimization mission report and benchmark matrix`. Then a metadata commit updating `GIT_STATUS.md` with the content milestone, commit hash, branch/push, remote verification, and the no-production-change statement.
4. **Push/verify:** `git push origin main` (or the branch), then `git ls-remote origin main` and `git rev-parse HEAD origin/main` must match; `git rev-list --left-right --count origin/main...HEAD` -> `0 0`; `git status` clean (aside from deliberate untracked artifacts). No force-push/rebase/history rewrite/branch-protection bypass.
5. **Update `GIT_STATUS.md`:** add a later-update section with the content milestone, file counts, push exit 0, remote hash, clean 0/0, and the explicit note that no production service/config/model/Hermes change was made. Keep the historical sections; do not overwrite them.
6. **Final report:** state the content commit, metadata commit, remote verification, what was tested/verified, what remains blocked/unverified, and the exact next action (approved maintenance window for the A/B). The mission controller completes only after the implementation/documentation commit is pushed and `origin/main` is verified to contain it; it does not complete on a benchmark alone.

## 12. Completion gates (A/B/C)

Phase 5 completes research/documentation, not the full mission. The next implementation work is governed by:

| Gate | Required outcome | Status |
|---|---|---|
| A. Production reliability | Resolve fallback, compression threshold, boot persistence, and recovery behavior | Open |
| B. Jarvis implementation | Install/test specialist profiles, skills, delegation, memory, task execution, Agent Zero, computer use, and voice | Open |
| C. Publication and soak | Acceptance tests, docs, rollback drill, 24–72 h soak, and verified GitHub publication | Open |

The experimental A/B tuning belongs in an approved maintenance window. It must not be mixed into ordinary production operation or silently change the live model. Gate A must pass before Gate B claims a reliable Jarvis; Gate C only after a measured soak and a verified remote commit. Phase 5 does not complete A/B/C.