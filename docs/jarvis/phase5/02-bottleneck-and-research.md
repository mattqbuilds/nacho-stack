# 2. Performance Bottleneck Analysis and 3. Research Findings (part 1)

This file covers the measured baseline, the 2.76–4.24 / 416 explanation, the mechanism, and the first half of the research (model, llama.cpp/MoE cache, MTP, KV/FA/multi-GPU). Part 2 (`02b-research-and-comparison.md`) covers Strata/alternatives, Hermes/Agent Zero/voice, and the alternative-technology comparison.

## 2.1 Measured baseline: current `:8082` Q4_K_XL

**Source:** `/tmp/q4xl-8082.log` (copied from `podman logs q4xl-8082`, 12,486 lines / 1.4 MB at 2026-12-29 05:14 UTC). The log is live and includes mixed user traffic, not a synthetic benchmark. Parsing rules: final `prompt eval time` / `eval time` lines per task; periodic `n_gen`/`tg` lines as a cross-check; `draft acceptance` at task end; release `n_tokens`/`truncated`. The log may include canceled tasks and short outputs; the long-output subset (≥100 tokens) is the decision-relevant sample.

| Metric | n | Min | Median | Mean | P90 | Max |
|---|---:|---:|---:|---:|---:|---:|
| Decode, final eval, all completed | 231 | 11.81 | 22.23 | 25.01 | 37.37 | 62.35 |
| **Decode, final eval, ≥100 output tokens** | **185** | **13.58** | **21.68** | **23.60** | **34.14** | **42.60** |
| Decode, periodic `tg` last per task, ≥100 output | 184 | 13.16 | 21.45 | 23.34 | 33.13 | 42.62 |
| Prefill, prompt ≥1,000 tokens | 129 | 180.87 | 387.67 | 385.82 | 462.93 | 718.89 |
| MTP acceptance, completed | 231 | 0.47 | 0.76 | 0.77 | 0.91 | 1.00 |
| MTP acceptance, ≥100 output | 185 | 0.47 | 0.75 | 0.76 | 0.90 | 0.98 |

The 62.35 max and 11.81 min are short-output/canceled/edge cases; the ≥100-token band (13.58–42.60, median 21.68) is the robust decode range. The 42.60 max is a high-watermark task (13,521 prompt / 14,049 output, 41.0 tok/s, acceptance 0.8346) and should not be treated as the steady-state target. The 50K/11K tasks with 4,000–9,000-token outputs are 19.1–26.3 tok/s; those are the practical deep-work numbers.

**Startup config from the log (authoritative):**

```
common_moe_cache_fit: MoE cache arguments, 21240 MiB of weights in the CPU:
  experts in the CPU     : kept as given
  --ubatch-size          : 2048 (2745 MiB of compute buffers on the devices,
                          the cache keeps 1107 MiB of experts in them during generation)
  --load-mode            : none (21240 MiB of host weights in pinned memory,
                          50695 MiB of RAM available)
  --moe-cache-cpu-share  : 0.00 (not measured on this machine)
  --threads              : 12, batch 12 (not changed)
  --moe-cache-mib        : 5846 (what 2 devices have free after the model,
                          the context, the compute buffers and the margins)
same as: --moe-cache-mib 5846 --moe-cache-cpu-share 0.00 -lm none -t 12 -tb 12 -ub 2048
the cache holds 33% of the weights in the CPU: --moe-cache-cpu-share may be faster
on this machine, scripts/moe-cache-tune.py measures it (see docs/moe-cache.md)
```

Also: `cache_reuse is not supported by this context, it will be disabled`; `n_slots = 1, n_ctx_slot = 131072, kv_unified = 'true'`; `server_run_i: model loaded`; `listening on http://0.0.0.0:8082`.

**Model metadata (`/v1/models`):**

```
id: /models/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf
n_vocab: 248,320
n_ctx: 131,072
n_ctx_train: 1,048,576
n_embd: 2,048
n_params: 56,376,690,560
size: 36,228,357,632
ftype: Q4_K - Medium
```

**Precision:** 36,228,357,632 × 8 / 56,376,690,560 = **5.14 bits/weight average**. Above the 4-bit floor. The 11.52 GB second shard is the IQ4_NL PLE/engram; the 24.72 GB first shard is the core. The current `-ot .ple_.*=CPU` and `-cmoe` put the expert/PLE working set in host RAM; the 21,240 MiB figure is the engine's CPU weight count, not the full 36.2 GB file (the rest is GPU-resident dense/non-expert weights, KV, and scratch).

### 2.1.1 Context-depth and task rows from the live log

| Task / record | Prompt tokens | Cached | Processed | Output tokens | Decode | MTP accept | Notes |
|---|---:|---:|---:|---:|---:|---:|---|
| 16K acceptance (derived, task 26077) | 16,247 | 13 | 16,234 | 31 | 18.41 | — | 26.606 s wall; prefill 23,125.37 ms / 16,234 = 702.00 tok/s; generation 1,683.89 ms / 31 = 18.41; release 16,278 / truncated 0 |
| 9.3K baseline (preserved) | 9,298 | 13 | 9,285 | 33 | 26.50 | — | 16.55 s wall; prefill 14,877.425 ms / 9,285 = 624.10; generation 1,207.362 ms / 33 = 26.50 |
| 50K task 241652 | 50,312 | — | — | 4,290 | 19.1 | 0.70981 | long-output, deep-work |
| 50K task 246412 | 50,379 | — | — | 1,129 | 22.4 | 0.80069 | long prompt, shorter output |
| 11,499 task 257785 | 11,499 | — | — | 8,971 | 26.3 | 0.85172 | long output |
| 11,259 task 243453 | 11,259 | — | — | 7,632 | 24.4 | 0.93513 | long output, high acceptance |
| 2,414 task 261381 | 2,414 | — | — | 2,650 | 22.1 | 0.73716 | medium |
| 13,521 task 246874 | 13,521 | — | — | 14,049 | 41.0 | 0.83460 | high outlier / short-ish output |
| 12,678 generated task 262458 | — | — | — | 12,678 (canceled at 49,145 total) | 25.2 periodic | — | canceled, not a completion |

The 16K 18.41 tok/s is a 31-token output; it is noisy and should not be used as the steady-state decode target. The 50K/11K rows with 4,000–9,000 outputs (19.1–26.3) are the better evidence. The 41.0 row is a high-watermark; the median 21.68 is the representative number.

**TTFT context:** the 16K prefill took 23.125 s; the 9.3K prefill took 14.877 s. At the median 387.67 tok/s, a 50K prompt is ~2.1 min before the first token; at the 718.89 max, ~1.2 min. The mission's 416 tok/s is consistent with the prefill band, but the interactive cost is TTFT, not prefill tok/s. The 16K acceptance test's 26.606 s wall is 23.125 s prefill + 1.684 s generation + overhead.

### 2.1.2 Historical `:8082` Strata baseline (2026-12-27)

From the Phase 3 report / GIT_STATUS (historical; Strata runtime is stopped now):

| Metric | Min | Median | Mean | Max |
|---|---:|---:|---:|---:|
| Decode tok/s | 23.9 | 74.0 | 74.66 | 135.4 |
| Prefill tok/s | 9.0* | 1,616.2 | 1,417.2 | 2,483.5 |

\* The 9.0 prefill minimum is a cold/error case, not representative. 489 requests; expert cache 6,293 slots / 6.97 GiB; ~96% hit; MTP 58–72%; 128K; INT8 KV; `--prefill 4096`; 5 pool workers + host; `pcie_frac 0.00` live (default 0.55); 13,056 MiB conversation cache; Q4-class compact pack. This is the throughput challenger: ~3.4× the Q4_K_XL median decode and ~4.2× the prefill median.

### 2.1.3 Historical `:8081` IQ4_XS two-slot bench (the mission's 2.76–4.24)

From the Phase 3 report (historical; the `qwen4-8081` container is exited 37 h ago):

| Phase | Slot | Prompt tok | Prefill tok/s | TTFT | Decode tok/s | Draft / accepted | Acceptance |
|---|---:|---:|---:|---:|---:|---:|---:|
| smoke (~8k/slot) | 1 | 8,143 | 336.9 | 24.17 s | 3.95 | 58 / 33 | 56.9% |
| smoke | 2 | 8,143 | 306.8 | 26.54 s | 2.79 | 47 / 39 | 83.0% |
| full (~20k/slot) | 1 | 20,017 | 417.9 | 47.90 s | 2.76 | 234 / 137 | 58.5% |
| full | 2 | 20,017 | 415.6 | 48.22 s | 4.24 | 227 / 141 | 62.1% |

Wall time for the full 2-slot phase: **142,037 ms**; 512 tokens / 142.037 s = **~3.6 tok/s aggregate**. The 2k/8k/16k/32k synthetic rows (n=2 for 2k/8k, n=1 for 16k/32k) were: 2k prefill 1,847 / decode 88.9 / TTFT 1.13 s; 8k 2,412 / 82.2 / 3.35 s; 16k 2,472 / 77.1 / 6.50 s; 32k 2,447 / 76.7 / 13.09 s. The full 20k/slot row is the source of the mission's 2.76–4.24 and ~416. It used `-cmoe`, `-ot .ple_.*=CPU`, `--moe-cache-fit`, `--parallel 2`, 65K, q8_0 KV, FA on, MTP n-max 2, cache-reuse 256, threads 10. All experts/PLE on CPU, two concurrent requests, 20K prompts per slot.

**Important interpretation:** the per-slot rates are not additive per-request latency. Both slots waited ~48 s for prefill; the aggregate 3.6 tok/s is 512 tokens / 142 s. This is a concurrency/offload stress test, not an interactive single-user benchmark. The current `:8082` is single-slot and has a 5,846 MiB GPU MoE cache; that is why it reaches ~21.7 tok/s median instead of ~3.6.

## 2.2 Why prefill is fast and decode is slow

**The core is arithmetic intensity and per-token weight traffic, not model quality.**

- Prefill processes a batch of ~20K tokens. The engine loads each weight once (or a few times) and performs ~20K dot-product/attention operations per weight. Arithmetic intensity is high; the GPU/CPU can be compute- or bandwidth-efficient per token. The 8081 full-phase prefill was 416–418 tok/s; the current 8082 median is 388 with a 719 max (short/cached prompts).
- Decode processes one token per step. Every weight that participates must be read again. With a MoE model, the routed experts dominate that read. If the experts live in host RAM and are streamed per token, decode is limited by memory bandwidth, not GPU compute. The 5600X / DDR4-3200 / dual-channel provides tens of GB/s, not hundreds. At 2.76–4.24 tok/s per slot, the per-token expert traffic is near sustainable bandwidth; more threads or a bigger batch will not fix it.
- The current 8082 has 21,240 MiB of expert/PLE weights in pinned host RAM, a 5,846 MiB GPU MoE cache, and `--moe-cache-cpu-share 0.00`. The cache is the hot set; misses are either uploaded to the GPU or computed on the CPU depending on the share. At 0.00, the CPU does not help with misses; the device handles them/upload path. The log says the cache holds 33% of the weights in the CPU and that a nonzero CPU share may be faster. That is the first hypothesis to test.
- The 8081 2-slot case compounds this: two requests share the CPU pool, PCIe, and any limited VRAM expert cache. Per-slot throughput collapses; the per-slot rates sum to ~7 tok/s, but wall-clock aggregate is ~3.6 tok/s because the slots finish at different times. The 20K prompts make TTFT ~48 s; the 256-token outputs are tiny relative to the prefill, so the decode rate is measured over a short window and is sensitive to scheduling.
- The current 8082 is single-slot, so there is no second request splitting the cache/CPU pool. It still has 21,240 MiB of CPU weights and a 5,846 MiB cache; the 21.68 median is the result of the cache hit path plus the CPU misses. The 50K/11K long outputs at 19–26 tok/s are the realistic deep-work numbers; the 41–62 maxima are short-output/edge cases.

**TTFT vs prefill tok/s:** a 20K prompt at 416 tok/s is a 48 s TTFT; a 16K prompt at 702 tok/s is ~23 s; a 50K prompt at ~388 tok/s is ~2.1 min. Prefill tok/s is useful for comparing prompt processing, but user responsiveness is TTFT and time-per-output-token. The report uses both.

## 2.3 Other factors and what is not the bottleneck

| Area | Current / evidence | Implication |
|---|---|---|
| MTP / speculative decoding | Current `--spec-type draft-mtp --spec-draft-n-max 2`; log acceptance median 0.75, p90 0.90, min 0.47, max 0.98. 8081 bench 56.9–83.0%. | Drafting helps when acceptance is high; at 21 tok/s the net depends on verification overhead. Test n-max 1 / 3 / off and spec off; measure net tok/s and TTFT, not just acceptance. |
| KV cache quantization | Current `-ctk q8_0 -ctv q8_0`; 131K cap, elastic actual usage. 16K peak GPU1 9,172 MiB used / 2,758 free; 5,846 MiB MoE cache after model/context/compute/margins. | KV is not the main lever at 16K/50K unless VRAM pressure is real. `q4_0` could free VRAM for the MoE cache/experts, but needs quality/long-context validation. Do not silently downgrade. |
| Flash Attention | `-fa on` current. | FA helps attention/prefill; it does not remove per-token weight reads. Keep; test once, not as the primary lever. |
| Batch / microbatch | Current `--parallel 1` (single stream); `--ubatch-size 2048`; `-b`/compute buffers 2,745 MiB. 8081 used `--parallel 2`. | Single user: 1 slot is correct. Multiple agents: continuous batching improves aggregate but drops per-slot latency; the 2-slot bench is not the interactive target. Test `-ub` 1024/2048/4096 for prefill/TTFT; it does not change decode much. |
| CPU threading | Current `--threads 12`, `-tb 12`, `-ub 2048`; 5600X 12 logical / 6 physical. The log says 12 threads/batch 12 not changed. | Decode is memory-bound; 12 threads is not automatically better. Test 6 / 8 / 12; avoid saturating all logical CPUs. More threads can help CPU expert compute if the cores are not saturated, but hyperthreads add contention. |
| NUMA / memory mapping | Single socket; no NUMA asymmetry. The log says 21,240 MiB host weights in pinned memory, 50,695 MiB RAM available; `--load-mode none`. | NUMA is moot on one CCD/socket. Pinned/mmap reduces load/first-inference latency and may help miss paths; it will not raise steady-state DRAM bandwidth. Test `mlock`/page-lock only if startup/miss latency matters. |
| NVMe vs RAM | The 36.2 GB model is in host RAM/page cache/pinned; NVMe holds the assets. The log says 50,695 MiB RAM available; no disk streaming in steady decode. | NVMe is load/startup and cold-miss latency, not steady decode. 64 GB RAM is enough to cache the working set; do not stream weights from NVMe for interactive use. |
| Multi-GPU / asymmetric placement | Current `--split-mode layer` across both GPUs; 9.3 GB on 3060 + 4.6 GB on Ti; 5,846 MiB cache across the two devices. | The Ti is co-allocated, not free. `--split-mode row` or an asymmetric layer placement may change PCIe/layer balance; test. Full 2-card tensor parallel is not feasible for 36.2 GB + KV on 20 GB total; layer split/asymmetric is the practical lever. |
| Expert caching / LRU | Current `--moe-cache-fit` -> 5,846 MiB, CPU share 0.00, 33% of weights in CPU. The log explicitly suggests a nonzero CPU share. PR #27861 is a GPU-resident LRU/swap design (draft); #30112 multi-GPU cache merged; discussion #24528; Inovello reports 17–29 tok/s with the expert cache on 2×3090; a fork adds persistent hot experts. | The current official cache is the production equivalent; the PR/fork is an advanced LRU/swap variant. The first A/B is `--moe-cache-cpu-share` 0.25/0.50/1.00 and `-cmoe`/PLE-offload removal. If the 8081 lane must serve interactive traffic, the LRU cache is the key missing technique; it is not a drop-in for the current 8082 build without testing. |
| Prompt caching / prefix stability | `--cache-reuse 256` is disabled by the context; the log shows LCP-similarity slot selection (`f_sim_best`, `f_keep`) and prefix reuse in production. Prefill median 388 includes warm/cache hits; the 16K/9.3K records use unique nonces/cold-ish prompts. | Prefix stability is a real production win. For fair benchmarks, force cold with a unique nonce and report warm separately; never let a cache hit masquerade as throughput. The current `--cache-reuse` no-op should be removed/ignored; LCP is the effective mechanism. |
| Context depth | 131,072 cap; actual 16K/50K rows; 32K blocked by an external task in the Phase 4 reconciliation; 64K+ not started. | Long-context stability is a separate test: 8K/32K/64K/96K/128K, KV trim/grow, compression correctness, memory/VRAM drift. The 16K PASS is historical/derived; do not treat 128K as verified. |
| What is not the bottleneck | Model quality (fixed), tool schemas (not measured), NVMe steady state, NUMA, FA for decode, batch for a single user, KV at 16K/50K unless VRAM pressure, MTP alone (it helps but acceptance varies). | Avoid spending the roadmap on those. The main levers are CPU expert/PLE residency, the MoE cache CPU share, KV VRAM pressure, split placement, and the Strata-vs-Q4 quality/throughput decision. |

**The 2.76–4.24 / 416 explanation in one paragraph:** the 8081 bench used all MoE/PLE weights on CPU (`-cmoe`, `-ot .ple_.*=CPU`), two concurrent slots, 20K-token prompts, and a 65K context. Prefill amortizes the weight reads over 20K tokens, so it reaches ~416 tok/s; decode reads the experts again per token, so with two slots sharing the CPU/PCIe/cache it falls to 2.76–4.24 per slot / ~3.6 aggregate. The current 8082 uses the same llama.cpp engine but a single slot, `--moe-cache-fit` with a 5,846 MiB GPU cache, and a 21,240 MiB CPU working set; it reaches a 21.68 median / 19–26 long-output band. The mission's premise is a real pathological config, not the current primary. The fix is not “more threads” or “more batch”; it is expert/PLE residency and the MoE cache CPU share, then a task-quality A/B against Strata Compact.

## 3. Research findings (part 1)

### 3.1 Model architecture, quantization, and file layout (public)

- Qwen4-35B-A3B: 35B core MoE, 3B active per token, 256 experts (8 routed + 1 shared), 40 layers, 2 KV heads, hidden 2048, ~20.5B per-layer n-gram PLE/engram, ~2B MTP, ~57B stored, native 1,048,576 context, hybrid Gated DeltaNet + Qwen Sparse Attention, vision, tool calling, thinking. Sources: Ollama tag `jetelain/Qwen4-35B-A3B`; SolsticeAI/Qwen4-35B-A3B-GGUF; zhengbingquant/Qwen4-35B-A3B-Luma-GGUF; agentspulse tutorial.
- Unsloth `UD-Q4_K_XL`: 24.7 GB core + 11.5 GB IQ4_NL engram + 0.9 GB mmproj (37 GB total); the local shards are 24.719 GB + 11.520 GB (core + engram; no mmproj in the GGUF). The `UD-Q8_K_XL` is 40.5 GB core + 21.8 GB Q8_0 engram + 0.9 GB mmproj (63 GB). The Ollama tag lists `q4` as the recommended sweet spot: ~21–25 t/s up to 112K on 8 GB laptops, ~41–48 t/s up to 256K on unified memory. Our 21.68 median is in the 8 GB-laptop band, despite two 12/8 GB cards, because the CPU expert/PLE working set and the 5.846 GB cache limit the hot set.
- Public quality notes (not this host): RULER-style 32K/64K/128K needle tests scored 1.000 for UD-Q3_K_XL / IQ4_XS / Q4_K_XL / Q8_K_XL (thinking off); 300 vision items: Q4_K_XL 0.880 vs Q8_K_XL 0.873. These are vendor/community measurements, not a task-quality A/B on this host. The Strata Compact drift/KL/sure-word numbers in `KNOWN_LIMITATIONS.md` are historical and single-set; do not treat them as a general quality claim.
- The Q4_K_XL average is 5.14 bpw from the live file size/params. The IQ4_XS 8081 path is a 4.25 bpw-class audit per Phase 3; the Strata compact pack is Q4-class. All are at or above the 4-bit floor; the Q4_K_XL has the most headroom.

### 3.2 llama.cpp 1.2.0, MoE cache, and the current build (public + live)

- llama.cpp v1.2.0 (2026-12-16) adds clef-2, Cohere Transcribe 2.0, Nemotron 3.5 Decision 8B BF16/DSpark drafts, renames Kolibri to Bienenelfe, and extends the MoE cache with in-graph expert lookup, pipelined direct I/O, and reuse of the prefill scratch space during decode. It also adds `qwen35` d2t draft-vocabulary trim for MTP (#29143, merged). The live build is `1.2.0-dev` (commit `6a72ead81`), after 1.2.0.
- The official docs (`docs/moe-cache.md`, manpages) define: `--moe-cache-mib N` (GPU cache for host-offloaded MoE experts, split among GPUs like layers; default 0/disabled); `--moe-cache-cpu-share F` (share of cache misses computed on CPU from host experts instead of uploaded, 0–1, default 0); `-cmoe/--cpu-moe` (keep all MoE weights in CPU); `--moe-cache-fit` computes the cache from free device memory minus model/context/compute buffers/margin, and `--moe-cache-cpu-share` defaults to 0 unless given. The docs say the CPU share is not measured at load; the best value is higher when RAM is fast against the link, lower when slow, and 0 on some machines. The live log's “may be faster” is exactly this caveat.
- PR #27861 (csantiago78) is a GPU-resident LRU cache for host-offloaded MoE expert weights, with cache hits on the GPU and CPU-computed misses; the Inovello writeup reports 17–29 t/s with the expert cache on 2×3090 (vs 18.9–19.1 baseline in their setup), and #30112 (multi-GPU MoE cache) was merged. Discussion #24528 proposed the RFC; a fork (neurall/llama.cpp) adds persistent hot experts, VRAM-filling auto-size, usage decay, adaptive swap, and CPU/GPU overlap. These are advanced/optional variants; the live build already has the official `--moe-cache-fit` path. The PR is not a drop-in replacement for the current 8082 without a build/test/task suite.
- The live build's `common_moe_cache_fit` line is the authoritative config: 21,240 MiB CPU weights, 5,846 MiB cache, 0.00 CPU share, 2,048 ubatch, 12 threads, `--load-mode none`. The 33% CPU figure and the “may be faster” note are the evidence for the first A/B. The cache is split across the two GPUs; the 5,846 MiB is what remains after the model/context/compute/margins, so increasing it is limited by VRAM unless KV/precision/placement changes free space.

### 3.3 MTP / speculative decoding (public + live)

- `--spec-type draft-mtp` uses the model's MTP head; `--spec-draft-n-max` sets the draft tokens. llama.cpp 1.2.0 adds d2t draft-vocabulary trim for Qwen3.5/MoE MTP (#29143), which can improve acceptance/speed by trimming the draft LM head. The live model has a 2B MTP head and uses n-max 2; the log's median acceptance is 0.75 (p90 0.90). The 8081 bench used n-max 2 and 56.9–83% acceptance.
- MTP is not automatically free: drafting costs compute/CPU, and verification overhead can offset gains at low acceptance or short outputs. The report's A/B should test n-max 1 / 2 / 3 / off, with the same prompts, temperature 0, and at least 256 output tokens; measure net decode/TTFT and acceptance, not acceptance alone. The current log's 41–62 maxima and 13–22 long-output band show the variance; the median is the decision metric.
- Alternative speculative methods (ngram/ngram-map/ngram-mod, draft-eagle3/dflash/dspark) are not configured for this model; the model's native MTP head is the relevant path. The mission asks about “MTP and alternative speculative decoding”; the evidence supports testing MTP n-max/off first, then n-gram/lookup if the model/output pattern is repetitive. Do not add a second drafter without a measured net gain.

### 3.4 KV cache, Flash Attention, threads, split mode, NUMA, NVMe (public + live)

- **KV:** current q8_0 K/V, 131K cap, elastic actual usage. KV quantization (q8_0 vs q4_0/k8v4) changes VRAM and long-context quality; q4_0 can free space for the MoE cache/experts, but it is a quality/long-context risk. The 16K peak (9,172 MiB used / 2,758 free) and the 5,846 MiB cache show the VRAM budget is tight; KV q4_0 is a plausible way to buy cache capacity, but the mission's 4-bit floor is for weights, not KV, and any KV change needs a long-doc/QA/tool suite. Do not silently downgrade.
- **Flash Attention:** `-fa on` is current; FA helps attention/prefill and some kernel efficiency, not per-token weight reads. Keep it; test as a control, not the primary lever.
- **Threads:** 12 logical / 6 physical; 12 threads/ubatch 2048 current. Decode is memory-bound; 6/8/12 is the test. More threads can help CPU expert compute if not saturated; hyperthreads can add contention. Measure prefill, decode, TTFT, and CPU utilization, not just tok/s.
- **Split mode / placement:** current `--split-mode layer` across both GPUs; 9.3 GB/4.6 GB. `--split-mode row` or an asymmetric layer placement may change PCIe/layer balance. Full 2-card tensor parallel is not feasible for 36.2 GB + KV on 20 GB total; the current split is already using both cards. Test row/asymmetric as a hypothesis; do not assume it helps.
- **NUMA:** single socket/CCX; no NUMA asymmetry. Pinned/mmap/page-lock may help load/miss latency; it will not raise steady-state DRAM bandwidth. Test only if startup/miss latency matters.
- **NVMe vs RAM:** the model is in host RAM/page cache/pinned; NVMe holds the assets. Steady decode does not stream from NVMe. NVMe is load/startup and cold-miss latency. 64 GB RAM is enough for the working set; do not trade RAM for NVMe in the interactive path.

The next part (`02b-research-and-comparison.md`) covers Strata/alternatives, Hermes/Agent Zero/voice, and the comparison table.