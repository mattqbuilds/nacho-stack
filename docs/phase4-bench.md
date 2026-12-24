# Phase 4 / Strata Qwen4-35B-A3B — Window A/B benchmark

Full harness, isolated results, profiles, controls, RCA, and runbook: [`mattqbuilds/phase4-bench`](https://github.com/mattqbuilds/phase4-bench) (main `b3ef9c7`; `engine-instrumentation-plan` `fe34a25`).

- Window A: isolated B0/E1 on 8081/8082, `8k_long`/`16k_long`, 2 reps, `/proc` + `nvidia-smi`. B0 8k: 18.961 s TTFT / 92.929 s total; 16k: 20.315 / 93.884. E1 8k: 19.522 / 97.262; 16k: 18.205 / 89.656. Profile: GPU 99%, 169.7 W, 64.8/64.9 C, VRAM 11195/733 MiB, CPU wchan `hrtimer_nanosleep`/syscall 230; handoff remains ambiguous.
- Window B: PROV/OFF/CACHE_LO on 8081–8083, same cases/reps. PROV aggregate 20.520 s TTFT / 93.262 s total; OFF 23.091 / 116.427; CACHE_LO 26.284 / 94.266. OFF is slower; CACHE_LO is mixed (8k TTFT 31.457 / 16k 16.435).
- Production 8080 restored after both windows; final instance `8d532eaab43e4029be5457de03650581`; smoke/checksum/unit/model verification passed. B0 remains production pending the 4-rep/6-case gate and explicit human sign-off. The old `37.670 / 31.065` reference is not reproduced; no reduction is claimed.
- Engine instrumentation: ambiguous; plan/branch prepared, not built/auto-applied. See `focused/engine_patch_plan.md` in `phase4-bench`.

## Remaining blocker — engine build / 4-rep gate (2026-12-24)

- Build: **BLOCKED** (`BLOCKED_NO_SOURCE_OR_BUILD_RECIPE`) — no Strata engine source/build recipe; installed engine is prebuilt C++; host lacks `cmake`/`ninja`/`rustc`/`cargo`/`clang`/`clang++`/`meson`. Build dir: `build/isolated-engine-instrumentation`; log: `build/isolated-engine-instrumentation/build_attempt.log`; detail: `focused/BLOCKED_engine_build.md` in `phase4-bench`.
- 4-rep/6-case gate: **NOT RUN** (build/tag precondition failed); no after-metrics fabricated; production not stopped for a gate. B0 remains production; no promotion without instrumented build/tag + gate + explicit human sign-off.
- Phase4-bench branch `engine-instrumentation-plan` commit `237087f` records the blocker; main remains `b3ef9c7`; no build tag.
