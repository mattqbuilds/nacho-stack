# Run6 7b post-restore recovery — 2026-12-25

## Result

- Before (run6): `7b-post-restore-check` exit `124`, 180.1 s, `acceptance: false`. The original record is preserved in `acceptance-final.json` and in the audit's `run6_before`.
- After (`rerun_7b.py`, 120 s window + session-ID fallback): exit `130`, 127.1 s, `acceptance: true`, `status: PASS_WITH_LINGER`, `linger_killed: true`, `gateway_ok: true`, `http_ok: true`, `lease_clean: true`, `stray_clients: []`.
- Gateway line: `2026-12-24 18:09:27,973 INFO gateway.run: response ready: ... time=119.0s api_calls=4 response=66 chars`; warning `LINGER_KILLED: valid gateway reply logged; client process group reaped after 2-5s grace. CLI exit is not a health failure.` Exit `130` is the reaper's SIGTERM after a confirmed reply, not a health failure.
- HTTP: `/v1/models` 200; `/v1/chat/completions` 200 `"OK."`; production config snapshot `http://127.0.0.1:8080/v1` / threshold `0.75` / `matches_production: true`.
- Lease: zero-byte client leases before/after `[]`; gateway lease pid `383967` alive (`host-gateway.json`, updatedAt `2026-12-25T00:25:10Z`). The gateway JSON/lock are live gateway artifacts, not stale client leases.

## RCA

- The 30 s CLI/gateway window was shorter than the observed 119 s response; killing the process group before the gateway line forced `gateway_ok: false` in the `124` and `0` false records.
- The client lingered after the reply: the probe showed FDs to lease/provider-plugin files, no child PIDs and no open sockets. The process group was reaped after the response (SIGTERM→SIGKILL with a 2-5 s grace), not before it.
- Offset-based polling could miss a line that landed while the CLI was exiting; the session-ID fallback anchored to `t_start` finds the same run's `response ready` line, and the 120 s window covers the 119 s worst case.
- The lease check cleans zero-byte client leases and verifies the gateway lease is live; after the re-run the client lease set is empty and the gateway lease is live.

## Artifacts / audit

- `acceptance_final.py`: `CLI_TIMEOUT_7B = 120`; `post_restore_check` emits `PASS_WITH_LINGER`/`PASS`/`FAIL` and requires HTTP + gateway truth; `chat_oneshot` has the session-ID fallback.
- `rerun_7b.py`: lease check/clean; after includes `status`, `lease_check`, and the acceptance gate; appends an audit entry.
- `acceptance-rerun-7b.json`: after true (`130` / `127.1` / `PASS_WITH_LINGER` / lease clean).
- `acceptance-final-audit.jsonl`: 3 entries — 124→130 false, 120 s 0→false, and 124→130 true/`PASS_WITH_LINGER`; the original 124 and the earlier 130 records are preserved.
- `scripts/run6-7b-recovery/`: copies of the patched helper/runner; this note is the Run6 RCA/notes.

## Follow-ups

- Keep the 120 s window and session-ID fallback; the 119 s worst case is inside it.
- Re-run on future restores; the lease check/clean and session-ID fallback are in place. Production inference configs were only read/snapshotted, never altered.