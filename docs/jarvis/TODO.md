# TODO.md

Remaining work and next actions, in priority order.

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