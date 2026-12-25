# Phase 4 changelog — 2026-12-24

## Verified baseline

- Production 8080 restored/healthy; final instance `8d532eaab43e4029be5457de03650581`; 30 benchmark rows, 0 non-OK; GPU1 72 MiB; zero stray PIDs.
- Window A (2 reps): B0/E1 on 8081/8082; B0 8k 18.961 s TTFT / 92.929 s total, 16k 20.315 / 93.884; E1 8k 19.522 / 97.262, 16k 18.205 / 89.656.
- Window B (2 reps): PROV/OFF/CACHE_LO aggregate; PROV 20.520 / 93.262 / 85.75 tok/s, OFF 23.091 / 116.427 / 66.90, CACHE_LO 26.284 / 94.266 / 86.65.
- The old `37.670 / 31.065` reference is not reproduced; no reduction is claimed.

## Engine instrumentation build / gate

- Attempt: branch `engine-instrumentation-plan` `fe34a25`; build dir `build/isolated-engine-instrumentation`; log `build/isolated-engine-instrumentation/build_attempt.log`.
- Result: **BLOCKED_NO_SOURCE_OR_BUILD_RECIPE** — no Strata engine source/CMake/Cargo/Makefile/build recipe; installed engine is prebuilt C++; host lacks `cmake`/`ninja`/`rustc`/`cargo`/`clang`/`clang++`/`meson`. No build/tag, no engine applied to 8080.
- 4-rep/6-case gate: **NOT RUN** (build/tag precondition failed); no after-metrics fabricated; production not stopped for a gate.
- Unblock: provide Strata engine source/source package and matching build toolchain; isolated build/tag; verify capability/checkpoints; run gate; then explicit human sign-off.

## Docs / git

- `phase4-bench` branch `engine-instrumentation-plan` commit `237087f` records the blocked build/gate and updates `MAINTENANCE_STATUS.json`, `BENCHMARK_SUMMARY.md`, `RCA.md`, and `RUNBOOK_DIFF.md`; push exit 0. Main remains `b3ef9c7`; no build tag.
- This changelog and `docs/phase4-bench.md` update the pointer; commit/push to `mattqbuilds/nacho-stack`.

## Run6 7b recovery (2026-12-25)

- `7b-post-restore-check` is green after the harness fix: exit `130`, 127.1 s, `acceptance: true`, `PASS_WITH_LINGER`, `gateway_ok`/`http_ok` true, lease clean, zero stray clients. The original `124`/180.1 s record is preserved; the audit JSONL has 3 entries (130 false, 0 false, 130 true/`PASS_WITH_LINGER`).
- Changes: 120 s CLI/gateway window, session-ID fallback when offset polling misses the line, lease check/clean, and decoupled HTTP/gateway status. See `docs/run6-7b-recovery.md`.