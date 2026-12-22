# VERIFICATION.md

Acceptance tests for the 2026-12-22 JARVIS deployment. Every result below is from live execution; no result is inferred from a plan or a successful download.

**Commit:** `45e62a52d7b129003639cf1cee266376f71e8d48` (short `45e62a5`)
**Push:** `7fcd07d..45e62a5  main -> main` on `https://github.com/mattqbuilds/nacho-stack.git`; `git ls-remote origin main` matches local HEAD.

## Results summary

| # | Acceptance test | Result |
|---|---|---|
| 1 | Strata reports expected version and model | PASS |
| 2 | Qwen4 successfully loads and responds | PASS |
| 3 | Active context configuration verified | PASS |
| 4 | Primary inference uses the RTX 3060 12GB | PASS |
| 5 | Voice services remain independently assigned to the RTX 3060 Ti | NOT VERIFIED (pre-existing gap) |
| 6 | Hermes can communicate with the primary endpoint | PASS |
| 7 | Hermes successfully executes representative tool calls | PASS |
| 8 | Context compression works with the installed Hermes version | PARTIAL — configured/trigger verified, no automated commit |
| 9 | Gemma 4 12B can be launched as the sole fallback | PASS |
| 10 | Failover does not cause GPU memory contention | PASS |
| 11 | The primary can be restored after fallback use | PASS |
| 12 | Existing voice functionality still works | PARTIAL — TTS verified; STT pre-existing gap |
| 13 | Existing production configuration can be restored | BACKUP VALIDATED; live rollback not exercised |
| 14 | Git diff contains only intended files | PASS |
| 15 | A Git commit exists and its hash is recorded | PASS |
| 16 | The commit is pushed and the remote branch verified | PASS |

## Detailed results

### 1. Strata version and model — PASS

- `strata 0.2.37 (build 0.1.89; python 3.12.15)`.
- `/v1/models` returned id `qwen4-35b-a3b-compact`, `status: loaded`, `context_length: 65536`.
- Engine command observed: `--max-context 65536 --kv int8 --mtp ... --vision ...` with PLE Q4.

### 2. Qwen4 loads and responds — PASS

- First test: 228 prompt tokens + 128 completion tokens in 8.03 s (15.9 tok/s including a thinking pass); content was in `reasoning_content` because the output budget was spent on reasoning.
- `reasoning_effort: low`: 38 reasoning tokens, 88 completion tokens, 3.04 s; correct answer.
- Default effort: 64 reasoning tokens, 102 completion tokens, 1.89 s for a simple factual answer.
- The endpoint accepts streaming and non-streaming chat completions and returns usage.

### 3. Active context — PASS

- `/v1/models` reports `context_length: 65536`.
- Runtime profile uses `--context 65536`; engine reports max context 65,536.
- Hermes `model.context_length` is 65,536.

### 4. Primary inference uses the RTX 3060 12GB — PASS

- While serving Qwen4: GPU 1 (RTX 3060) `11,173 MiB` used; GPU 0 (RTX 3060 Ti) `3,166 MiB` (desktop/compositor overhead).
- Strata plan and runtime confirm `--gpu 1` selects the 12GB 3060; the Ti is not allocated to primary inference.
- The two GPUs are not treated as a unified pool.

### 5. Voice services independently assigned to the RTX 3060 Ti — NOT VERIFIED

- No voice service is running. The Ti shows ~3,166 MiB of desktop/compositor usage, not a dedicated voice workload.
- Piper TTS is CPU-based and does not use the Ti.
- The task's voice GPU assignment is therefore unproven; this is a pre-existing gap, not a regression. See `KNOWN_LIMITATIONS.md`.

### 6. Hermes communicates with the primary — PASS

- `hermes chat` returned `PRIMARY OK`.
- Agent log: `model=qwen4-35b-a3b-compact provider=custom in=36150 out=85 total=36235`, no fallback activation for that session.

### 7. Hermes executes representative tool calls — PASS

- A single Hermes session ran a terminal command (`nvidia-smi --query-gpu=...`) and read the first 15 lines of `README.md`, then reported both.
- Outputs included the 3060 at 11,203 MiB and the Ti at 2,966 MiB, and the README content.

### 8. Context compression — PARTIAL

**Configured and verified:**
- Compression enabled; threshold 0.5, target ratio 0.2, protect last 20 / first 3.
- Effective trigger 55,705 tokens (85% of 64K), confirmed in telemetry (`effective_threshold`).
- Preflight and overflow attempts are logged with structured telemetry.

**Not achieved:**
- CLI-resumed sessions report `last real provider prompt 0`, so preflight defers even at 63,297 estimated tokens.
- Probes aborted with `insufficient_messages` (single/early turns) and `would_grow` (protected head/tail left too little middle).
- A fresh 4-turn session with three 220-paragraph duplicate blocks showed the model condensing them and recalling `MARKER_ONE_aa11` / code `111`, but this is model-level condensation, not a Hermes compressor commit; no `commit_status: committed` telemetry.

**Conclusion:** The feature is configured and the trigger is understood, but an automated compression commit has not been demonstrated. This is recorded as a limitation with next steps (gateway/TUI path or Hermes update; do not weaken protections without evidence).

### 9. Gemma 4 12B as sole fallback — PASS

- With Strata stopped, `llama-gemma.service` started and served the existing Gemma QAT model.
- Hermes log: `Fallback activated: qwen4-35b-a3b-compact → google/gemma-4-12B-it-qat-q4_0-gguf:Q4_0`.
- Query returned `FALLBACK OK`.
- Gemma was the only fallback configured; no other fallback provider exists.

### 10. Failover without GPU contention — PASS

- Primary stopped first; port 8080 free; 3060 returned to 53 MiB before Gemma started.
- Gemma loaded with ~6,264 MiB on the Ti and ~6,395 MiB on the 3060 — total ~12.6 GB, but no primary was resident.
- No simultaneous primary/fallback state was observed.

### 11. Primary restored after fallback — PASS

- Gemma stopped; port free; 3060 returned to 53 MiB.
- `strata runtime start --profile launch-jarvis-primary --wait 600` returned ready with config verified and generation checked.
- `/v1/models` showed `qwen4-35b-a3b-compact`, 65,536, loaded; GPU 1 ~11,173 MiB.
- Hermes returned `PRIMARY OK` using the primary model, no fallback.

### 12. Existing voice functionality — PARTIAL

- Piper 1.2.0 with `en_US-lessac-medium`: generated 2.43 s of audio (115,872-byte WAV), RTF 0.042, `pw-play` exit 0.
- STT is not operational: the faster-whisper base cache has no model weights (~2.7 MB total). This was pre-existing.
- No VAD service is installed.
- So TTS works; full voice input/output does not, and that is a pre-existing gap.

### 13. Production configuration restorable — BACKUP VALIDATED, LIVE ROLLBACK NOT EXECUTED

- Six backups in `/var/home/nacho/backups/jarvis-2026-12-22/`:
  - `hermes-config.yaml.bak`, `hermes-env.bak`
  - `llama-gemma.service.bak`, `service.json.bak`
  - `llama-gemma.service.32k.bak`, `service.json.32k.bak`
- YAML/JSON parse validation passed; env key/value parse passed.
- Full live rollback was not performed to avoid unnecessary churn. The documented order is in `FAILOVER.md`: stop Strata, restore Gemma unit/service files, daemon-reload, start Gemma; restore Hermes config last if needed.

### 14. Git diff contains only intended files — PASS

- Staged/committed: `README.md`, `docs/architecture.md`, and `docs/jarvis/{AGENTS,PROJECT,DECISIONS,TASK_STATE,TODO,CHANGELOG,VERIFICATION,FAILOVER,KNOWN_LIMITATIONS}.md`.
- Pre-existing untracked `PLAN_JARVIS_STRATA.md` and `install.sh` were left untouched and are not in the commit.
- `git diff --cached --check` clean.

### 15. Commit hash — PASS

- Commit `45e62a52d7b129003639cf1cee266376f71e8d48` (short `45e62a5`).
- Message: `feat(jarvis): deploy Qwen4 Strata primary with Gemma fallback`.
- 10 files changed, 529 insertions, 53 deletions.

### 16. Push and remote branch — PASS

- `git push origin main` exit 0: `7fcd07d..45e62a5  main -> main`.
- `git ls-remote origin main` returned `45e62a52d7b129003639cf1cee266376f71e8d48`, matching local HEAD.

## Measurements

| Item | Value |
|---|---|
| Strata version | 0.2.37 (build 0.1.89, Python 3.12.15) |
| Primary model | `qwen4-35b-a3b-compact`, 65,536 context, INT8 KV, MTP, vision, PLE Q4 |
| Primary VRAM | ~11,173 MiB on 3060 (GPU 1); ~3,166 MiB desktop on Ti |
| Gemma VRAM while serving | ~6,264 MiB Ti + ~6,395 MiB 3060 |
| Inference | 15.9 tok/s incl. thinking; 3.04 s low-effort simple answer; 1.89 s default simple answer |
| Piper TTS | 2.43 s audio, RTF 0.042, playback exit 0 |
| Compression trigger | 55,705 tokens (85% of 64K) |
| Commit | `45e62a52d7b129003639cf1cee266376f71e8d48` |

## Deviations and errors encountered

- `strata launch --json` is not a valid flag; used human/plan output instead.
- `--family qwen4` resolved to the wrong family; correct token is `qwen4-35b-a3b`.
- `--model Compact` without a family silently resolved to an unrelated model; always pass the family.
- Early compression probes were 305 KB (~82,610 tokens) and single-message, over the window and unsupported by the protector rules; re-probed at controlled sizes.
- Gemma served at 32,768 tokens, below Hermes' 64K minimum and below a ~38K Hermes prompt; raised the serving context to 65,536 (model files unchanged).
- CLI-resumed sessions do not anchor provider usage, deferring compression; recorded above.

## Remaining problems / next actions

1. Demonstrate an automatic compression commit via the gateway/TUI or after an Hermes update; otherwise keep the limitation documented.
2. Add boot persistence for the Strata runtime or a `jarvis-up.sh` wrapper; test after reboot.
3. Resolve STT/VAD or explicitly keep them out of scope; current voice is TTS-only.
4. Exercise a live rollback once, then re-apply the JARVIS config, and record the result.
5. Re-run the acceptance table after any reboot, Strata update, or Gemma unit change.