# CHANGELOG.md

## 2026-12-27 — Qwen4-35B-A3B isolation rollout (:8081, OpenJarvis)

### Added

- `docs/jarvis/qwen4-8081-rollout.md` — full rollout record: model/quant choice, verified launch flags with rationale, ten pitfalls hit-and-fixed (podman loopback bind, mmap load stall, cache-reuse disabled, reasoning preservation, SELinux label, env-var noise, bench prompt-token math, bare-`wait` deadlock, empty timing file via log watermark, prefix-cache-masked prefill), measured VRAM footprint + GPU-isolation audit, OpenJarvis wiring, context-guard record, rollback.
- Runtime artifacts (not in git, per AGENTS.md): `/var/srv/data/ai/models/launch-qwen4-8081.sh`, `/var/srv/data/ai/models/bench-qwen4-8081.sh`, `/var/srv/data/ai/openjarvis/` (uv venv, `config.toml`, `env.sh`), model weights under `/var/srv/data/ai/models/qwen4-ud-iq4-xs/`.
- OpenJarvis context guard (`/var/srv/data/ai/openjarvis/compaction_guard.py`, auto-installed by the venv's `sitecustomize.py` so it survives `pip install -U openjarvis`): pre-flight compaction at 45,875 est tokens (70% of the 65,536-token slot) so long sessions never reach `EngineContextLengthError`; class-level wrap of `generate`/`stream`/`stream_full` covers every engine path incl. InstrumentedEngine (no bypass); hardened iterative truncation (marker-overhead accounting, zero-shrink stop, 32-pass cap, never removes whole messages); unit-tested 2026-12-27. Hygiene is an archive-only weekly user timer — no cron on this host.

### Changed

- Topology: new loopback-only inference endpoint `http://127.0.0.1:8081/v1` (llama.cpp build 13559, container `qwen4-8081`, GPU0 only). Strata :8082, :8080, Samba :445, Hermes :8742 untouched.
- `bench-qwen4-8081.sh` hardened: `--cold` restart + per-run nonce defeat the KV prefix cache (a cached run measures nothing — the 2026-12-27 00:22 run had `cache_n=19,012`, 4 tokens evaluated); per-slot timings parsed from completion JSON first with a journald-logs fallback (the old `wc -l` watermark produced an empty `server-timing.txt`); explicit per-PID `wait` replaces the bare `wait` that deadlocked on the VRAM sampler; stale-PID sweep on start; 2-slot ~16k smoke preset runs before the 40k phase.

### Verified

- Hardened cold bench completed (`bench-results-20261227-014041`): `cache_n=0` on every slot in both phases — the prefix-cache fix holds. 2×20k prefill ~417 t/s per slot (TTFT ~48 s), decode 2.76/4.24 t/s per slot, 2m22s wall for both slots; results recorded in the rollout doc.
- E2E `jarvis ask` against :8081 through OpenJarvis: correct answer, 5.6 s wall, rc=0; context guard inert on short prompts as designed.

## 2026-12-22 — JARVIS deployment (Strata primary, Gemma fallback, Piper voice)

### Added

- `docs/jarvis/AGENTS.md` — working rules, topology, commands, change discipline.
- `docs/jarvis/PROJECT.md` — project purpose, components, data flow, hardware mapping.
- `docs/jarvis/DECISIONS.md` — key choices and rejected alternatives.
- `docs/jarvis/TASK_STATE.md` — verified vs unverified state.
- `docs/jarvis/TODO.md` — remaining work.
- `docs/jarvis/VERIFICATION.md` — acceptance tests with measured results.
- `docs/jarvis/FAILOVER.md` — controlled fallback/restore procedure.

### Changed

- `README.md` — replaced the stale Windows baseline with the verified Linux/JARVIS stack; corrected GPU order (GPU 0 = 3060 Ti 8GB, GPU 1 = 3060 12GB primary); documented endpoints, fallback, voice, compression, and limitations.
- `docs/architecture.md` — replaced the Windows-era layout with the current Linux architecture: Strata profile, Gemma fallback, Hermes config, ports, voice, failover, network rules, open items.

### Operational changes (not in git)

- Started Strata profile `launch-jarvis-primary` on port 8080, RTX 3060 only, 65,536 context, INT8 KV, MTP/vision on, PLE Q4.
- Pointed Hermes primary at `qwen4-35b-a3b-compact`; added one Gemma fallback entry.
- Raised Gemma serving context from 32,768 to 65,536 in `llama-gemma.service` and `service.json` (model files unchanged).
- Backed up prior config to `backups/jarvis-2026-12-22/`.
- Tested controlled failover: Strata stopped → Gemma served → Strata restored → Hermes primary.

### Notes

- Pre-existing untracked `PLAN_JARVIS_STRATA.md` and `install.sh` were left untouched and are not part of this commit.
- STT remains non-operational (incomplete faster-whisper cache); no VAD service exists.
- Hermes automatic compression commits remain unverified in CLI-resumed sessions; documented in `KNOWN_LIMITATIONS.md`.