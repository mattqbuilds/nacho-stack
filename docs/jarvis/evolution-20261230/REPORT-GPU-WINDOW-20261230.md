# GPU Maintenance Window — Execution Report (2026-12-30)

## Outcome

The authorized GPU maintenance window executed. Both staged benchmarks produced recorded results, and the original production container was restarted and independently verified: config matches `evidence/production-snapshot-20261230.json`, health is 200, a real completion returns `ACCEPTANCE-OK`, and the production tool-reliability harness passes 7/7.

Mission status is **not COMPLETE**: the 24-hour soak and broader acceptance domains remain PENDING (see "Remaining work").

## Timeline (UTC, 2026-12-30)

- 22:14 — Production `q4xl-8082` stopped; preflight clean (config matches snapshot, port 8082 free, GPU1 idle).
- 22:14–22:54 — MTP benchmark, first two attempts. Attempt 1 aborted on a script bug (`/app/llama-server` passed as a positional argument although it is the image ENTRYPOINT). Attempt 2 (run c) produced data but had two script defects: `/metrics` returned 501 (production has no `--metrics`) and `/health` returned 200 before model load (baseline "healthy after 0s").
- 22:56–23:00 — MTP benchmark run d with the fixed script (warmup readiness probe, timings parsed from the response `timings`). mtp2 case complete; baseline case was cut short when the background runner terminated the script early, so the baseline completion was captured manually from the same container (identical flags, port 8091, model).
- 23:01–23:23 — Adapted-model run: first attempt started a container with no device mappings (`HostConfig.Devices: []`); llama.cpp logged "compiled without support for GPU offload" and the model ran CPU-only (0.51 t/s decode). That measurement is invalid and was discarded. The harness was not run against that CPU-only state.
- 23:23–23:40 — Adapted container restarted with `--gpus all` (podman NVIDIA CDI): GPU0 6.7 GB, GPU1 7.8 GB, no CUDA warnings. 7-case harness: PASS 7, FAIL 0, ERROR 0.
- ~23:52 — Production restarted (`podman start q4xl-8082`, exact rollback: the original unmodified container).
- ~23:57 — Production healthy after the ~9.5 min cold load (consistent with the pre-window baseline).
- ~00:02 — Production harness: PASS 7, FAIL 0, ERROR 0.

## MTP benchmark results

Timings are from the chat-completion `timings` object (prompt 38 tokens, 256 generated tokens, temperature 0).

| Run | MTP (t/s) | Baseline (t/s) | Delta | Draft tokens accepted |
|---|---:|---:|---:|---:|
| Run d (fixed script) | 7.434 | 5.753 | +29.2% | 137 / 234 (58.5%) |
| Run c (earlier script) | 6.968 | 6.192 | +12.6% | 137 / 234 (58.5%) |

- MTP acceptance was identical across both runs (137/234), i.e. 58.5% of drafted tokens accepted.
- Decode throughput varies by ~0.5 t/s between runs; the MTP advantage is positive in both (+12.6% to +29.2%) but a single pair is not a precise estimate. Report the range, not one cherry-picked delta.
- Run d's baseline was captured manually from the orphaned baseline container (same image, flags, port, and model) after the background runner terminated the script mid-case; it is a valid paired measurement, documented here as a deviation.
- `/metrics` is not enabled on production (501); the scripts now parse `timings` from the response instead.

## Hermes-adapted model results

- Compatibility: the adapted GGUF loads on the installed llama.cpp build with the production flag set (`--jinja -ngl 99 -cmoe -ot '.ple_.*=CPU' --moe-cache-fit --split-mode layer --ctx-size 131072 --parallel 1 --kv-unified -fa on -ctk q8_0 -ctv q8_0 --cache-reuse 256 --threads 12`).
- Tool-call formatting and structured behavior: 7/7 harness PASS (selection, argument correctness, and correct no-tool behavior), 0 FAIL, 0 ERROR.
- Resources with `--gpus all`: GPU0 6.7 GB, GPU1 7.8 GB at load; no CUDA warnings.
- The first attempt was CPU-only (0.51 t/s) because the container had no device mappings; that run was discarded, not reported as a result.
- No production change was made. Alternative-model results are evidence for a future decision only.

## Production restoration verification

- Container `q4xl-8082` Up; `/health` 200.
- Real completion: `Say ACCEPTANCE-OK` returned the token, `finish_reason: stop` (1024-token budget; the model reasons, so short budgets return empty content).
- Config: `CONFIG_MATCH` against the snapshot (Cmd, Entrypoint, mounts/RW, restart policy) via `evidence/config_extract.py` and `evidence/live-config.json` / `evidence/snapshot-config.json`.
- GPU allocation: GPU0 6936 MiB used, GPU1 9148 MiB used (model split across both).
- LAN proxy: `http://192.168.0.32:8083/health` 200.
- Neighbors: agent-zero Up; Hermes gateway 8742 and Agent Zero 5080 listening.
- Harness: 7/7 PASS, 0 FAIL, 0 ERROR (`evidence/production-harness-20261230.log`).

## Script defects found and fixed (isolated benchmark scripts only)

1. `/app/llama-server` passed as a positional argument although it is the image ENTRYPOINT — removed.
2. Missing `--security-opt label=disable` (production's existing SecurityOpt) — SELinux Enforcing denied reading the shared model directory; added to match production.
3. `/health` 200 before model load — replaced with a warmup completion readiness probe.
4. `/metrics` 501 — metrics now parsed from the response `timings`.
5. Adapted bench: switched GPU passthrough to `--gpus all` after the `--device` mapping produced a CPU-only container.

No production settings, model, or container config were changed.

## Remaining work / PENDING

- 24-hour soak: not started (PENDING). Completion criteria: 24 h of representative single-slot workload, recording success rate, latency distribution, decode/prefill t/s, VRAM/RAM/CPU, context behavior, memory growth, stuck processes, and log errors.
- Broader acceptance domains (Agent Zero, delegation, coding/debugging, memory, RAG, compression, long context, CUA, voice, scheduling, recovery, security) were verified previously and are not all re-run post-window; the post-window gate is the harness 7/7 plus the restoration checks above.
- Telemetry preview: not applied (separate plan; interrupts the live session).
- Bench container cleanup: temporary containers are stopped; removal is pending the unattended-command guard.

## Evidence index

- `evidence/mtp-run-20261230c.log`, `evidence/runs/mtp-run-c/` — earlier MTP attempt data (archived).
- `evidence/mtp-run-20261230d.log`, `evidence/mtp-mtp2-{response.json,metrics.txt}`, `evidence/mtp-baseline-{response.json,metrics.txt}` — run d results.
- `evidence/adapted-harness.log`, `evidence/adapted-smoke-response.json` — adapted harness and smoke.
- `evidence/production-harness-20261230.log`, `evidence/post-restart-completion.json`, `evidence/live-config.json`, `evidence/snapshot-config.json`, `evidence/config_extract.py` — restoration evidence.
- `GPU_RUNBOOK.md` — runbook with the corrected acceptance probes and this window's record.