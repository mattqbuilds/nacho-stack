# CHANGELOG.md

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