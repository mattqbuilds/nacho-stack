# KNOWN_LIMITATIONS.md

Verified 2026-12-22. These are real gaps or deviations, not marketing.

## 1. Hermes automatic compression commits not verified

**Config:** compression enabled; threshold 0.5, target ratio 0.2, protect last 20 / first 3 messages. Effective trigger 55,705 tokens (85% of the 64K window).

**Observed:**
- CLI-resumed sessions report `last real provider prompt 0`, so preflight compression defers even when the estimated context is far above 55,705.
- Early/single-turn probes abort with `insufficient_messages` (not enough protected/older messages to summarize).
- A probe with 9 messages and a large middle aborted with `would_grow`: the protected head (8,658) and tail (13,220) left too little compressible middle, and the summary would have grown the context.
- A fresh 4-turn session with three 220-paragraph duplicate blocks showed the model condensing them and correctly recalling `MARKER_ONE_aa11` / code `111`. That is model-level condensation, not a Hermes compressor commit, and no `commit_status: committed` telemetry was emitted.

**Why it matters:** The requirement is automatic compaction before the context limit with recovery. The config is present, but an automated commit has not been demonstrated in the CLI path. A session that exceeds 64K without compression would fail/reset.

**Next:** Test through the Hermes gateway/TUI where usage anchors, or update Hermes and retest. If needed, tune protections or the threshold with evidence; do not weaken recent-turn preservation by default.

## 2. STT and VAD are not operational

- The `faster-whisper-base` cache contains ~2.7 MB of metadata/blobs but no model weights, so transcription cannot run.
- No VAD service is installed.
- This is a pre-existing gap. Piper TTS is verified and unchanged.

**Next:** If voice input is required, download/verify an STT model and run a mic end-to-end test; add/configure VAD separately and assign it to the Ti per the voice plan.

## 3. No boot unit for the Strata runtime

The primary runs via `strata runtime start --profile launch-jarvis-primary`. There is no systemd user unit yet, so it does not auto-start after reboot. Start it manually or add/test a unit (see TODO.md).

## 4. Live rollback not exercised

Backups are present and parse correctly (Hermes YAML/ENV, llama service JSON, plus 32K-specific copies). A full live rollback was not performed to avoid unnecessary churn; the exact restore order is in FAILOVER.md.

## 5. Voice GPU assignment not demonstrated

No voice service is running, so the Ti's dedicated voice role cannot be measured. Piper is CPU-based. The Ti is not allocated to primary inference, but "voice runs on the Ti" remains unproven until a voice workload exists.

## 6. Gemma context change (intentional deviation)

Gemma's serving context was raised from 32,768 to 65,536. This was necessary because Hermes requires ≥64K for compression/fallback and a simple prompt was ~38K tokens. Model files, quant, split mode, and KV cache are unchanged; the model's trained window is 262,144. This is documented in DECISIONS.md.

## 7. Compact quality tradeoff

The model README reports Compact drift 89.288%, KL 0.213052, and a 3.69% sure-word delta versus Ultra on a single 36-prompt set; the hardest-prompt score was 75.62% (Compact) vs 91.87% (Ultra). That is one test set, not a general quality claim. Compact was chosen for the 12GB primary fit, not because it matches Ultra.

## 8. Pre-existing untracked files

`PLAN_JARVIS_STRATA.md` and `install.sh` were untracked before this task and were left untouched. They are not part of the JARVIS commit and may be stale.