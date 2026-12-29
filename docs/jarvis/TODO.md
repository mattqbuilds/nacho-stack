# TODO.md

Remaining work and next actions, in priority order.

## Completion gates (A/B/C)

- **A. Production reliability:** resolve fallback, compression threshold, boot persistence, and recovery behavior.
- **B. Jarvis implementation:** install/test specialist profiles, skills, delegation, memory, task execution, Agent Zero, computer use, and voice.
- **C. Publication and soak:** acceptance tests, docs, rollback drill, 24–72 h soak, and verified GitHub publication.

Phase 5 completes research/documentation, not the full mission. The experimental A/B belongs in an approved maintenance window and must not be mixed into ordinary production operation. Gate A must pass before Gate B claims a reliable Jarvis; Gate C only after a measured soak and a verified remote commit.

## Phase 6 — persistent controller (RUNNING / BLOCKED)

- One controller: `jarvis-mission.service` → `mission_supervisor.py` → `mission_controller.py`; observer is read-only.
- `COMPLETE` only when E2E delegation/task/computer use, compression, recovery, boot persistence, soak, acceptance, and docs publication all PASS. Missing reports are PENDING; stale/weak COMPLETE is corrected to BLOCKED.
- Current state: service active/enabled, supervisor PID 2598070, last controller PID 2599371, recovery PASS, boot PASS, `BLOCKED: BLOCKED`/`COMPLETE: PENDING`; missing E2E delegation/task/computer use, compression, soak. Not COMPLETE; no publication.
- Service restart/recovery verified; boot units enabled/active; container start times unchanged.
- 2026-12-29: compression threshold fixed to 93,750/125,000 (backup `~/.hermes/config.yaml.20261229T070000Z.bak`); compression test runner waiting for idle slot, no PASS report. E2E Agent Zero endpoint blocked (`host.docker.internal`→169.254.1.2:8082 refused; live model 127.0.0.1:8082 via pasta), so `task_execution` remains BLOCKED; no E2E PASS. Controller remains `RUNNING`/`BLOCKED`; no publication.
- Live gateway restart UNVERIFIED (Hermes gateway guard blocks restarting the gateway from inside its process tree); run from a separate shell. Host reboot not executed; boot enablement/linger/boot units are configured.
- Details: `docs/jarvis/phase6/PERSISTENT_CONTROLLER.md`.

## Phase 5 high priority (2026-12-28/29)

1. **Restore/configure a fallback.** `hermes config get fallback_providers` is `[]` and `llama-gemma.service` is inactive. Decide whether to restore Gemma 4 12B QAT or another approved local fallback. If yes, back up the current Hermes config/units, start the fallback in an approved window, verify exclusive VRAM, `/v1/models`, a real completion, and one tool task, then restore/configure Hermes fallback. If no, document that there is no automatic fallback and the risk. Do not claim an active fallback until verified.
2. **Resolve the compression threshold inconsistency.** Hermes context is 125,000 but `threshold_tokens` is 49,152 (0.75 × 65,536). Determine whether the compressor uses a 65,536 budget or the value is stale. Test 0.65/0.70/0.75 and `threshold_tokens` with a compression-correctness suite (key facts, tool pairing, no lost turns, no orphaned tool calls, summary not grow). Keep `protect_last_n 20` / `min_tail_user_messages 3` / `max_attempts 3`. Try the gateway/TUI path or an Hermes update for an automatic commit; the CLI path is unverified.
3. **Add boot persistence.** Create a quadlet/systemd user unit + health check for `q4xl-8082` (with the exact recorded cmdline/image), Strata if used, and Agent Zero (quadlet/version pin/memory cap). Test after a reboot or by stop/start; verify `:8082`, `:5080`, and the Strata profile as applicable. Do not start two inference services.
4. **Run the approved maintenance-window A/B.** Start with `--moe-cache-cpu-share` 0.25/0.50/1.00, then `-cmoe`/PLE offload removal, then KV q4_0, split mode, threads, and MTP n-max. Use `scripts/jarvis_phase5_bench.py` (idle guard, `--confirm-traffic`) and the matrix in `docs/jarvis/phase5/BENCHMARK_MATRIX.md`. 3 reps for screens, 4 for decision cells; no production change without approval; keep the old container intact; rollback <5 min.
5. **Run the Strata-vs-Q4_K_XL task-quality A/B.** Same 10-task suite, runner/pack/quant/context labels, paired reps. If Strata Compact wins on task success at acceptable latency/VRAM/RAM, promote it as the interactive profile with backup/rollback/canary; if Q4_K_XL wins, keep it and tune. Do not revert on tok/s alone.
6. **Add STT/VAD push-to-talk.** faster-whisper small/base int8 CPU + Silero VAD (512-sample/16 kHz frames); Piper TTS remains the output. Measure WER, TTFA, interruption latency, false triggers, CPU. Defer barge-in/always-on until the push-to-talk path passes. The physical mic is present; the live user-voice path is unverified.
7. **Soak/regression/rollback drill.** 24–72 h mixed load, 8–24 h sessions with compression/trim/grow, 100-task regression, long-doc QA, coding tasks, tool accuracy, interrupted-task recovery, VRAM/RAM drift, crash/restart, rollback <5 min. Promote only with measured task success and a clean canary/observation.
8. **Update docs/GIT_STATUS and commit/push.** This Phase 5 document set is ready for review; after the user approves the commit, validate/review/scan, commit, push, verify `origin/main`, and update `GIT_STATUS.md`. Leave pre-existing untracked acceptance files alone unless cleanup is requested.

## High priority

1. **Verify Hermes automatic compression through the intended runtime path.**
   - CLI-resumed sessions report `last real provider prompt 0`, deferring preflight.
   - Test via the Hermes gateway/TUI where usage anchors, or update Hermes and retest.
   - If a commit succeeds, record the telemetry (`commit_status: committed`) and remove this limitation.
   - If not, consider whether `protect_last_n: 20` / `protect_first_n: 3` need tuning for long single-document sessions — but do not weaken production continuity without evidence.

2. **Add boot persistence for the Strata runtime.**
   - Option A: a user systemd unit that runs `strata runtime start --profile launch-jarvis-primary` with a health check.
   - Option B: document the manual command and a small `jarvis-up.sh` wrapper.
   - Test after a reboot or by stopping/starting the unit; confirm port 8080 and 65,536 context return.

3. **Resolve STT/VAD or explicitly record them as out of scope.**
   - The faster-whisper base cache has no model weights. If STT is required, download/verify a model and run an end-to-end mic test.
   - If VAD is required, install/configure a VAD service and assign it to the Ti per the voice plan.
   - Until then, document voice as TTS-only.

## Medium priority

4. **Validate live rollback.**
   - Restore the backed-up Hermes config/unit/service.json into a temporary HERMES_HOME or staging location and verify parsing/keys, or perform a full rollback and re-apply the JARVIS config.
   - Record the result in `VERIFICATION.md`.

5. **Re-test after any reboot or Strata update.**
   - Confirm profile ready, `/v1/models` 65,536, Hermes primary, VRAM on the 3060 only.
   - Re-run failover/restore if the runtime or Gemma unit changed.

## Low priority / optional

6. Run `strata retune` later if decode speed or VRAM headroom warrants it; current deployment uses `--tune skip`.
7. Review the stale pre-existing untracked `PLAN_JARVIS_STRATA.md` and `install.sh`; decide whether to commit, replace, or remove them (they are not part of this commit).
8. Sanitization audit before any public visibility change (personal paths, hostnames, keys, `git log -p`).