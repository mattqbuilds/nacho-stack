# Jarvis Phase 1/2 records (current)

This folder mirrors the verified Phase 1/2 records from `/var/srv/archive/ai/jarvis-project`, the current Bazzite local-AI workstation working copy. The existing `docs/jarvis/PROJECT.md`, `TASK_STATE.md`, `VERIFICATION.md`, and `KNOWN_LIMITATIONS.md` are the older 65K/8080/Piper Phase 1 record; this folder is the current 8082/Agent Zero/Samba record and supersedes them for current-state verification. Keep the older files for history.

## Mapping

- Project root documentation: `MISSION.md`, `RESEARCH.md`, `INSTALLATION.md`, `ARCHITECTURE.md`, `CONFIGURATION.md`, `SECURITY.md`, `ACCEPTANCE.md`, `ROLLBACK.md`, `STATE.json`.
- Sanitized Phase 2 evidence: `evidence/`.
- Runtime audio (`*.wav`) is intentionally not included; `.gitignore` excludes it. Transcripts, summaries, hashes, and logs are included where safe.
- Old raw logs such as `evidence/test-*.txt` are not included; the sanitized current evidence is in `evidence/`.
- No secrets, `.env` files, memory/conversation databases, model weights, caches, or runtime state are included.

## Current result snapshot

- A: partial — live monitor-loopback pipeline works; physical microphone is silent/dead, so live user voice is not verified.
- B: pass — Hermes delegates to the A0 CLI; 21-byte file.
- C: pass with temporary F4 enabled for a controlled retry, then revoked; 24-byte file; computer use disabled afterward.
- D: pass — persisted fact retrieved in a new session.
- E: pass — file+browser subtask; only 8082/8742 present; no second inference server.
- F: pass — only 445 LAN-allowed; container reaches only 8082; no stray processes; 8080 free.
- Automatic compression: failing/blocked; 125K pin below the engine’s 131072; prune/reclaim failures and historical Solar fallback. 200K–225K remains UNMET.

`GIT_STATUS.md` records the repository, branch, commit hash, push result, remote verification, and intentionally excluded files.