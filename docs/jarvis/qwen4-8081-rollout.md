# Qwen4-35B-A3B on :8081 — Isolated Jarvis Rollout (2026-12-27)

## What was staged

| Piece | Choice | Location |
|---|---|---|
| Model | Qwen4-35B-A3B **UD-IQ4_XS** (unsloth GGUF, 29.8 GiB, 2 shards) + built-in MTP head | `/var/srv/data/ai/models/qwen4-ud-iq4-xs/` |
| Engine | `ghcr.io/ggml-org/llama.cpp:server-cuda` (**build 13559**) in Podman | container `qwen4-8081` |
| Bot framework | **OpenJarvis 1.0.4** (Stanford Scaling Intelligence Lab), uv venv, Python 3.13 | `/var/srv/data/ai/openjarvis/` |
| Endpoint | `http://127.0.0.1:8081/v1` — **loopback-only on host** | `-p 127.0.0.1:8081:8081` |

**Hands-off list honored:** :8082 (Strata, GPU1), :8080, Samba :445, Hermes :8742, DP-3/HDMI-A-3/DP-4 — none touched. GPU policy: **GPU0 (3060 Ti) only** via `CUDA_VISIBLE_DEVICES=0`; no GPU pooling (AGENTS.md rule).

## Launch flags (all verified present in build 13559)

Script: `/var/srv/data/ai/models/launch-qwen4-8081.sh`

```
-m <shard1 gguf>            # shard 2 auto-loaded
--host 0.0.0.0 --port 8081  # see pitfall #1; host mapping keeps it loopback-only
--jinja                     # embedded chat template (reasoning preserved by default)
-ngl 99                     # all GPU-fittable layers to GPU0
-cmoe                       # ALL MoE expert weights -> CPU (Unsloth recipe for this model)
-ot ".ple_.*=CPU"           # ~11 GiB PLE n-gram/Engram tables -> pinned host RAM
--moe-cache-fit             # auto-sizes: moe-cache-mib 668, load-mode none, ubatch 512
--ctx-size 65536 --parallel 2 --kv-unified   # 65536 ctx PER SLOT (unified KV; cache behavior: pitfall #10)
-fa on -ctk q8_0 -ctv q8_0  # flash attention + quantized KV (headroom)
--spec-type draft-mtp --spec-draft-n-max 2   # MTP is built into the quants (no --draft-model needed)
--cache-reuse 256           # accepted; server disables it for this context (see pitfall #3)
--threads 10                # 5600X = 12 logical cores; 2 left for Strata/system
```

### Why these flags
- **arch is `qwen4exp`** (verified from GGUF metadata): 35B total / 3B active, 256 experts (8+1 shared active), 40 layers, plus a **20B n-gram/Engram embedding table** (`blk.N.ple_*`, ~11 GiB) and a 2B MTP head.
- **VRAM math (GPU0, ~5.3 GiB free at start):** non-expert weights ~2.0 GiB + KV 1.15 GiB + compute 0.35 GiB + MTP draft → server settles at **~6.7 GiB used / ~1.1 GiB free**. Experts + PLE (17.5 GiB) go to **pinned host RAM** (`--load-mode none`, chosen automatically by `--moe-cache-fit`; 40 GiB RAM available).
- **`--moe-cache-fit`** computed `--moe-cache-mib 668` from free VRAM (5284 − 2013 model − 1151 ctx − 354 compute − 1024 margin − 72). A hardcoded 512 was too small to cache even one expert layer.
- **`--kv-unified`**: each of the 2 slots gets the **full 65536** context (without it, ctx splits 32K/slot). Prefix-cache reuse is real (pitfall #10), but "cross-slot prompt sharing" was **not** demonstrated in the bench logs — observed hits were reuse from prior traffic in the same slot. Treat cross-slot sharing as unverified until a dedicated test.
- **MTP**: unsloth README confirms MTP is built into all quants → `--spec-type draft-mtp` alone works (the repo's separate `MTP/*.gguf` file is downloaded but unused by llama.cpp).

## Pitfalls hit (and fixes) — keep these in mind before re-launching

1. **`--host 127.0.0.1` inside the container breaks rootless podman port forwarding.** pasta accepts the host connection then resets it (`Connection reset by peer`) because nothing listens on the container's non-loopback address. Fix: bind `0.0.0.0` **inside** the container; the host-side `-p 127.0.0.1:8081:8081` still makes it loopback-only.
2. **mmap + CPU-offloaded tensors = brutally slow first load** (~8.5 min of page-faulting at 17–40 MB/s) and slow first inference. `--moe-cache-fit` auto-selects `--load-mode none` (pinned host buffers) → **5.5 s load** on warm page cache.
3. **`--cache-reuse` is disabled by the server** for this context type (`cache_reuse is not supported by this context`). Prefix sharing comes from `--kv-unified` instead.
4. **Reasoning preservation is ON by default** (jinja template): short tests can burn all `max_tokens` on reasoning. Expect `reasoning_content` in responses; disable per-request or with `--no-reasoning-preserve` if unwanted.
5. **Podman GPU passthrough** requires `--security-opt label=disable` (SELinux/NVML), plus `--device nvidia.com/gpu=all`.
6. The image sets `LLAMA_ARG_HOST`/`LLAMA_ARG_PORT` env defaults — harmless, CLI args override them (warnings are expected noise).
7. **Bench prompt token math was off by ~2×.** The synthetic paragraph is ~530 chars ≈ **95 tokens** (measured via `/tokenize`), not the ~55 the old script comment assumed: 320 paragraphs = **30,416 tokens**, not the intended ">16k". A 30k prefill × 2 slots on the RAM-pinned-expert GPU is brutally slow and blew the 25-min job cap. Fix: `BENCH_PARAS` knob (default 210 → **~20k tokens**, inside the 16k–24k band); the script now verifies the count via `/tokenize` and warns if out of band.
8. **Bare `wait` deadlocked the bench.** The VRAM sampler is a background child (infinite loop); `wait` with no args waits for *all* children, so it never returned — `kill $SAMPLER_PID` and the result writes never ran. The 2026-12-26 run's slots finished but `wall.txt`/`server-timing.txt` were never written. Fix: wait on explicit curl PIDs (per-PID `wait "$pid"`, which also captures each slot's exit code) — never a bare `wait`.
9. **`server-timing.txt` came out empty — the log-watermark trick silently failed.** The old script took a `podman logs` line count (`wc -l`) as a watermark and diffed it after the run; that produced nothing here, so the 2026-12-26 run recorded zero timings. Fix (2026-12-27 rewrite): parse each slot's `timings` block from its completion JSON **first** (`prompt_n`, `cache_n`, `prompt_ms`, `prompt_per_second`, `predicted_n`, `predicted_per_second`, TTFT); `podman logs --since <start>` is a fallback only, and only for file/json-file log drivers — never the piped-`wc -l` watermark.
10. **Prefix-cache hits masked the prefill measurement.** The 2026-12-27 00:22 run reported `cache_n=19,012` per slot with **4 tokens evaluated** — the synthetic prompt was fully served from KV cache left over from earlier runs, so prefill/TTFT were never measured. Fix: `--cold` (restart for a clean KV cache) **and** a unique per-run nonce prepended to every prompt, so no slot and no prior run can hit the prefix cache. The bench now warns loudly if `cache_n` is non-trivial — a cached "benchmark" measures nothing.

## VRAM footprint (measured, `nvidia-smi`)

| GPU | Used after launch | Free | Role |
|---|---|---|---|
| GPU0 RTX 3060 Ti 8 GB | ~6.7–6.8 GiB | ~1.1 GiB | Qwen4 server (weights/KV/MTP/moe-cache) |
| GPU1 RTX 3060 12 GB | 11.1 GiB (unchanged) | 0.79 GiB | Strata :8082 — untouched |

System RAM after launch: ~24 GiB used of 62 GiB (Strata ~20 GiB + 17.5 GiB pinned model weights + desktop).

GPU-isolation audit (2026-12-27): the container sees the host GPUs by UUID — `CUDA_VISIBLE_DEVICES=0` inside `qwen4-8081` is physical **GPU0 (RTX 3060 Ti)**. GPU1's ~11.1 GiB is **Strata's Qwen4-35B resident on :8082**, not bench activity; the bench never touches GPU1. :8080/:8082/:8742/:445 and the display outputs (DP-3/HDMI-A-3/DP-4) were not touched at any point.

## OpenJarvis wiring

- venv: `/var/srv/data/ai/openjarvis/.venv` (Python 3.13, `openjarvis==1.0.4`)
- config: `/var/srv/data/ai/openjarvis/config.toml` → `[engine.llamacpp] host = "http://127.0.0.1:8081"`, `default_model` = the `-m` path (llama-server's model id)
- env wrapper: `/var/srv/data/ai/openjarvis/env.sh` (`JARVIS_BACKEND_BASE_URL=http://127.0.0.1:8081/v1`, concurrency 2, retries 3). Note: `JARVIS_NUM_CTX` there is **inert for this backend** — OpenJarvis only reads it on the ollama engine path; the real slot size comes from the server's `--ctx-size 65536 --parallel 2 --kv-unified`.
- usage: `cd /var/srv/data/ai/openjarvis && source env.sh && jarvis ask "..."` / `jarvis gateway` (multi-channel) / `jarvis agents`
- E2E verified 2026-12-27: `jarvis ask --no-stream --no-context --agent ''` answered correctly in 5.6 s wall (rc=0). Guard correctly did not fire on a short prompt — `compaction.log` stays empty until a compaction actually happens.
- Nothing written under `~/.openjarvis` (isolated by design).

## Context guard — OpenJarvis pre-flight compaction (hardened 2026-12-27)

Long OpenJarvis sessions can outgrow the 65,536-token slot and die as `EngineContextLengthError`. A pre-flight guard compresses **before** the request reaches the engine. Runtime copy: `/var/srv/data/ai/openjarvis/compaction_guard.py` (outside git per AGENTS.md — the venv is the deploy target).

- **Entry point:** `sitecustomize.py` in the venv's site-packages (survives `pip install -U openjarvis`) installs the guard at interpreter start — verified 2026-12-27: a bare `venv/bin/python` start reports `_OpenAICompatibleEngine._compaction_guard_applied == True`. Disable with `JARVIS_COMPACT_GUARD=0`.
- **Trigger:** `min(JARVIS_COMPACT_AT_TOKENS=78,000, int(0.70 × 65,536)) = 45,875` est tokens — fires ~20k tokens before the server would 400. Estimation uses OpenJarvis's ~4 chars/token heuristic; measured Qwen4 BPE is ~5.6 chars/token on this corpus, so it fires slightly early (intended).
- **Path coverage:** `SimpleAgent._generate` → `engine.generate()` → `InstrumentedEngine.generate()` → `_inner.generate()`. InstrumentedEngine calls only the inner engine's PUBLIC `generate`/`stream`/`stream_full` (grep-verified 2026-12-27), and the guard wraps exactly those three class methods — no bypass path exists. Re-install is a no-op (`_compaction_guard_applied`).
- **Action ladder:** rule-based tool-dump truncation → tiered summaries → oldest-message content truncation (never removes whole messages, so tool-call/result pairing survives). `_hard_truncate` is iterative with churn guards: a cut must net-shrink by more than the 59-char marker, zero-shrink stops immediately, hard cap of 32 passes. Unit-tested 2026-12-27 (zero-shrink, marker-overhead, already-marked, system-only, cap, trigger value).
- **Events:** stderr + `/var/srv/data/ai/openjarvis/compaction.log`.
- **Hygiene:** the weekly `openjarvis-archive.timer` user unit is **archive-only** (stale transcripts → `/var/srv/archive`). There is **no cron on this host** — nothing rewrites a live session mid-turn, which would thrash the KV prefix cache this guard exists to protect.

## Benchmark results (>16k prefill, 2-slot concurrent decode)

Run `bench-results-20261227-014041` (slots=2, `--cold`, per-run nonce; hardened 2026-12-27 script). The pitfalls #9/#10 fixes are verified in this run: **`cache_n=0` and `cached_tokens_total=0` on every slot of both phases** — no prefix-cache masking, timings parsed from each slot's completion JSON. Raw output: `/var/srv/data/ai/models/bench-results-20261227-014041/` (smoke + full subdirs, per-slot JSON, wall/usage/timing/VRAM files).

| Phase | Prompt tok/slot | cache_n | Prefill t/s (slots 1/2) | TTFT | Decode t/s (64/256 tok) | Wall, both slots |
|---|---|---|---|---|---|---|
| smoke 2×8k | 8,143 | 0 | 336.9 / 306.8 | 24.2 / 26.5 s | 3.95 / 2.79 | 52.8 s |
| full 2×~20k | 20,017 | 0 | 417.9 / 415.6 | 47.9 / 48.2 s | 2.76 / 4.24 | 142.0 s (2m22s) |

- **Prompt tokens:** 8,143/slot smoke (16,286 total); 20,017/slot full (40,034 total) — inside the 16k–24k band after the `/tokenize` verification (pitfall #7). Both slots' curls exited rc=0 in both phases.
- **Prefill:** ~307–418 t/s per slot. The 20k phase sustains ~417 t/s vs ~337 at 8k — longer prefills amortize better on the CPU-expert layout. TTFT ≈ prefill time (no queueing observed at 2-slot concurrency).
- **Decode:** 2.76 / 4.24 t/s per slot on the full run (~7.0 t/s aggregate while both slots are busy). The slot-to-slot spread is CPU contention, not GPU: `-cmoe` pins all expert weights to host RAM, so decode streams experts through the CPU and the two slots share it.
- **MTP speculation:** 137/234 (58.5%) and 141/227 (62.1%) draft acceptance on the full run.
- **VRAM during test:** GPU0 6.98–7.29 GiB used (peak sample 7,292 MiB), 0.56–0.88 GiB free, util 5–100% — matches the ~6.7–6.8 GiB idle footprint plus transient compute. GPU1 baseline unchanged at 11,140 MiB used / 790 MiB free (Strata); one transient 11,616 MiB sample is Strata's own `--kv-grow` expansion while serving traffic — the bench never issues GPU1 work.

## Rollback

```bash
podman stop qwen4-8081 && podman rm qwen4-8081   # frees GPU0; :8080/:8082/:445/:8742 unaffected
# optional: rm -rf /var/srv/data/ai/models/qwen4-ud-iq4-xs   (frees 32 GiB disk)
```

Restart is one command: `bash /var/srv/data/ai/models/launch-qwen4-8081.sh` (loads in ~6 s warm).