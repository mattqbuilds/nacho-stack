# Phase 3 — Optimization Mission Report: Local-First Jarvis on Bazzite

**Mission:** Engineer a Superior Local-First Jarvis Agentic AI System
**Date:** 2026-12-27
**Scope:** Bazzite/Fedora Atomic, Ryzen 5 5600X (12 logical / 6 physical), 64 GB DDR4-3200, RTX 3060 12 GB (GPU 1, inference), RTX 3060 Ti 8 GB (GPU 0, displays), rootless Podman, Hermes Agent, Strata, Qwen4-35B-A3B, OpenJarvis.
**Status:** Research + measured assessment. **No production changes were made.** :8082, :8080, :445, :8742 and DP-3/DP-4 were left untouched. All proposals are reversible.
**Evidence policy:** *Verified* = measured on this host or read from a live config/log/process. *Hypothesis* = plausible but not measured here. *Untested* = no data. Public/vendor/community numbers are labeled as such and are not claimed as this host's results.

---

## 0. Executive summary

1. **The mission's 2.76–4.24 tok/s and 416 tok/s are real, but they are from the isolated :8081 llama.cpp test, not the :8082 Strata production path.** The :8081 run uses 2 slots, all MoE experts on CPU (`-cmoe`), PLE on CPU (`-ot .ple_.*=CPU`), a 65,536 context, 2 × ~20k-token prompts, and 256-token completions. It is a concurrency/offload stress test, not an interactive single-user benchmark.
2. **:8082 Strata production is the interactive baseline.** 489 requests were parsed from the engine log: decode **median 74.0 tok/s** (mean 74.66, min 23.9, max 135.4); prefill **median 1,616 tok/s** (mean 1,417, max 2,483; the 9.0 minimum is a cold/error case). Expert cache: **6,293 slots / 6.97 GiB**, ~96% hit, MTP acceptance **58–72%**. This is the number to optimize, not 3–4 tok/s.
3. **The 2.76–4.24 per-slot decode is a CPU-offloaded, 2-slot artifact.** Two concurrent requests double expert misses and PCIe copies and split the cache; the per-slot rates sum to ~7 tok/s, but because the slots finish at different times, wall-clock aggregate is **~3.6 tok/s** (512 tokens / 142 s). It is not a fair comparison to a single :8082 slot. Do not tune it as if it were interactive.
4. **416 tok/s prefill is not "fast" for a 20k prompt.** Slot 1: 20,017 / 417.9 ≈ **47.9 s TTFT**; slot 2: 20,017 / 415.6 ≈ **48.2 s**. Per-slot prefill throughput is high; request latency is long. Use TTFT and time-per-output, not prefill tok/s, for responsiveness.
5. **Why prefill is fast and decode is slow:** prefill amortizes weight reads over 20k tokens; decode reads weights per token. With all experts on CPU and 2 slots, decode is memory-bandwidth-bound. 3–4 tok/s per slot is near what a 5600X/DDR4-3200 CPU pool can sustain for that expert traffic. More threads or a bigger batch will not fix it; the fix is GPU expert residency (Strata does this) or a smaller/less-offloaded model.
6. **Recommended architecture:** keep **Strata :8082** as primary with Hermes on :8082; keep **OpenJarvis :8081** as an isolated execution/benchmark lane; do **not** move interactive traffic to llama.cpp :8081. Use :8081 only for computer-use/browser/terminal execution and for offline A/B, never concurrently with :8082 benchmarks.
7. **Live/config drift must be reconciled before any A/B:** the running :8082 process uses `--spec 3 --spec-long-ctx 3072 --lookup-max-t 12`, `--max-context 131072`, `--conversation-cache-mib 13056`; the profile JSON says `--spec 2`/65,536. The architecture doc says :8080 and compression 0.50; the live Hermes config uses :8082 and 0.75. The live values are what Hermes sees. The docs are stale, not the running service.
8. **Agent Zero is not installed.** `/var/srv/data/ai/openjarvis` is OpenJarvis 1.0.4 and is the separate execution environment. The mission's "Agent Zero" premise does not match this host. Do not plan around an Agent Zero that is not there.
9. **Highest-value next steps are not exotic engine swaps:** (a) stop/isolate :8081 before clean benchmarks, (b) A/B Strata spec 2 vs 3, pool workers, `pcie-frac`, prefill chunk, and KV int8 vs k8v4 on a shadow port or an approved maintenance window, (c) fix Hermes compression/tooling/memory, (d) add STT/VAD for voice, (e) build the task/verification suite. Expect single-digit-to-low-teens percent gains from Strata tuning, not 10×. Voice/STT and memory/tooling are likely larger perceived wins.
10. **No production changes were made.** :8082/:8080/:445/:8742/DP-3/4 were left untouched. :8081 is a separate experiment; if it is not actively used, stop it before benchmarks to free GPU 0 (4.67 GiB) and ~21 GiB RAM.

---

## 1. Current architecture assessment

### 1.1 Topology and live endpoints

```text
Hermes Agent (desktop/CLI, :8742)
  ├─ primary → Strata :8082 (GPU 1, RTX 3060 12 GB, 128K, int8 KV, expert cache)
  │             └─ Qwen4-35B-A3B compact + PLE + MTP draft
  ├─ fallback/comparison → Gemma (if configured; :8080 not listening as of 2026-12-27)
  └─ execution/delegation → OpenJarvis :8081 (GPU 0, RTX 3060 Ti 8 GB, llama.cpp, 2 slots)
                             └─ Qwen4-35B-A3B UD-IQ4_XS, CPU experts, PLE CPU, MTP

GPU 0 (Ti 8 GB): desktop/compositor + OpenJarvis 4,674 MiB compute + display
GPU 1 (3060 12 GB): Strata 11,140 MiB / 12,288 MiB, 790 MiB free, 98% util
RAM: ~37 GiB used, ~40 GiB buff/cache, ~24 GiB available
NVMe: model assets, logs, benchmarks (878 GiB free)
```

Live verification (2026-12-27):

| Endpoint | Engine | Model / quant | Context | Slots | VRAM | CPU / notes | Status |
|---|---|---|---|---:|---:|---|---|
| :8082 | Strata 0.1.89 (sm_86) | `qwen4-35b-a3b-compact` + PLE + MTP | 131,072 | 1 (serve) | 11,140 / 12,288 MiB, 790 free | 5 pool workers on CPUs 1–5, host on 0, aux 6 off; AVX2; PCIe 26.3 GB/s → `pcie_frac 0.00` (live; Strata default 0.55) | serving |
| :8081 | llama.cpp / OpenJarvis 1.0.4 | `Qwen4-35B-A3B-UD-IQ4_XS` (2 shards, 32 GB, 4.25 bpw) | 65,536 | 2 (`--parallel 2`) | 4,674 MiB compute on GPU 0 (7,136/8,192 total, 726 free) | `-cmoe`, `-ot .ple_.*=CPU`, `--moe-cache-fit`, `-fa on`, KV q8_0, MTP n-max 2, `--cache-reuse 256`, `--threads 10` | serving |
| :8080 | — | — | — | — | — | — | no listener |
| :8742 | Hermes | — | — | — | — | — | listening (not touched) |
| :445 | Samba | — | — | — | — | — | untouched |

- The :8081 `/v1/models` response reports `n_params: 56.37B`, `size: 32GB`, quant `IQ4_XS` at 4.25 bpw. The model name is Qwen4-35B-A3B; the 56.37B figure is the server's total checkpoint parameter count (it may include draft/MTP or non-active tensors). Confirm the GGUF metadata before using either number as the active parameter count. Do not equate 56.37B with 35B active.

### 1.2 What :8082 is actually doing

From the live process command line and engine log:

- `--max-context 131,072 --conversation-cache-mib 13,056 --mtp <draft> --spec 3 --spec-long-ctx 3072 --lookup-max-t 12`
- `--prefill 4096 --kv int8 --kv-grow --expert-cache auto --ple-io direct --vision`
- Native dense: 492 matrices, **1,770.7 MiB** in a 1,772 MiB slab; token embedding BF16 970 MiB in mapped host memory.
- MTP draft: 403 MiB VRAM (experts 308 MiB, dense 65 MiB); 1,829 MiB/s read.
- HC Q8_0 projections: 0.34 GiB VRAM.
- Q4S experts: **11.34 GiB** mapped from `Qwen4-35B-A3B-Compact.strata`, OS page cache; CPU pool for VRAM misses.
- Expert cache: **6,293 slots / 6.97 GiB VRAM**, profile 10,240 ranked pairs, 256-pair fill-ahead, 1,573-slot floor; pre-filled in 3.5 s; hit path 6,293 resident experts decided on device. Logs show 93–97% hit over the session.
- Elastic K/V: 16,384 of 131,072 cells in VRAM (0.21 of 1.42 GiB); the expert-cache floor gives K/V room below slot 5,012 as context grows.
- CPU pool: 5 workers on logical CPUs 1–5, host thread on 0 (draining too), aux CPU 6 off at start (a request can turn it on). 18 tasks/phase, 6 participating threads. AVX2+FMA+F16C.
- PCIe probe: 26.3 GB/s host→device; live `pcie_frac 0.00` (Strata default 0.55). ADAPT_FETCH is on because this card has ≤16 GiB.

This is a mature, deliberately tuned setup: GPU dense + GPU expert cache + CPU expert pool for misses + long-context KV growth + native MTP. It is not a default llama.cpp config.

### 1.3 Hermes configuration (live)

- Model: `qwen4-35b-a3b-compact`; `base_url: http://127.0.0.1:8082/v1`; `api_key: strata-local`; `context_length: 125,000`; `max_tokens: 131,072`; temperature 0.6; top_p 0.95; top_k 20; reasoning effort high; vision CPU.
- Compression: enabled; `threshold: 0.75` (trigger 93,750 tokens at 125k); `target_ratio: 0.20` (≈18,750-token tail); `protect_last_n: 20`; `min_tail_user_messages: 3`; `max_attempts: 3`; `checkpoint_required: false`; `progress_notices: false`.
- CLI toolsets: **18** (`browser, clarify, code_execution, computer_use, connections, cronjob, delegation, file, image_gen, memory, mobile_device, session_search, skills, terminal, todo, tts, vision, web`). Hermes composes per platform; the actual per-request schema cost depends on which are enabled and how they are rendered. I did **not** measure tokens saved by trimming; treat dynamic toolsets as a hypothesis until measured.
- Skills: `~/.hermes/skills` contains the installed skill library (3D, code, security, etc.). `memory-wiki` is available. Delegation, code execution, computer use, cron, session search, and TTS are present.
- Compression note: the old architecture doc's 0.50 / 55,705-token trigger is stale. The live config is 0.75 / 93,750. The 0.75 threshold is late for some long agentic tasks; test 0.65–0.70 with compression-correctness checks. `checkpoint_required: false` means lossy compaction can proceed without a durable pre-compress checkpoint; filesystem snapshots and Hermes tool checkpoints are the recovery path. Do not enable `checkpoint_required` unless a memory provider that implements the v2 checkpoint contract is configured, or the gate will block compaction.

### 1.4 Separate execution environment and voice

- **OpenJarvis 1.0.4** is installed at `/var/srv/data/ai/openjarvis`; its config points at `http://127.0.0.1:8081` and the UD-IQ4_XS model path. It is the separate execution/agent lane, not Agent Zero.
- **Agent Zero is not installed** (`/var/srv/data/ai` contains `models` and `openjarvis` only). Any plan that assumes an Agent Zero install is based on a stale premise.
- **Voice:** Piper TTS is present and CPU-oriented. No STT or VAD component was found in the stack. The mission's low-latency voice input is therefore an unbuilt capability, not a configured one. Piper handles output; input needs a local ASR/VAD path.
- **Vision:** Strata loads its own vision tower on CPU (qwen3VL merger, 27 layers, width 1152) in 0.6 s; the Strata profile sets `gpu: false`. It can read screenshots, but CPU vision is not a low-latency path for continuous screen understanding.
- **Scheduling:** a systemd user timer runs `openjarvis-archive`; Hermes has a `cronjob` tool. There is no cron daemon on the host. Prefer systemd timers for infrastructure checks and Hermes cron for agentic reminders.

### 1.5 Documentation/config drift (important)

| Item | Live / current | Older doc/profile | Action |
|---|---|---|---|
| Primary endpoint | :8082 Strata | architecture doc says :8080 | Reconcile docs to :8082; keep :8080 as fallback/scratch |
| Context | 131,072 | profile 65,536; doc 65,536 | Confirm whether 128K is intentional; A/B 64K vs 128K |
| Spec | `--spec 3`, long-ctx 3,072, lookup 12 | profile `--spec 2` | A/B 2 vs 3 vs 4; do not change live without approval |
| Conversation cache | 13,056 MiB | profile 13,056; log head 13,312 | Treat 13,056 as current; note log-head discrepancy |
| Compression trigger | 0.75 / 93,750 | doc 0.50 / 55,705 | Update doc; test 0.65–0.70 for agentic long tasks |
| Separate execution | OpenJarvis 1.0.4 | docs/GIT_STATUS mention Agent Zero | Correct docs; Agent Zero absent |
| Hands-off list | :8082, :8080, :445, :8742, DP-3/4 | — | Preserve; all experiments need shadow port or approval |

---

## 2. Performance bottleneck analysis

### 2.1 Measured data

**:8082 Strata production log (489 parsed requests):**

| Metric | Min | Median | Mean | Max |
|---|---:|---:|---:|---:|
| Decode tok/s | 23.9 | 74.0 | 74.66 | 135.4 |
| Prefill tok/s | 9.0* | 1,616.2 | 1,417.2 | 2,483.5 |

\* The 9.0 prefill minimum is a cold/error case; it is not representative. The 74.0 median is the interactive baseline. The 135.4 max is likely short prompts/heavily cached requests.

**:8081 llama.cpp synthetic bench (2 slots, 2 × ~20k tokens, 256 output tokens):**

| Phase | Slot | Prompt tok | Prefill tok/s | TTFT | Decode tok/s | Draft / accepted | Acceptance |
|---|---:|---:|---:|---:|---:|---:|---:|
| smoke (~8k/slot) | 1 | 8,143 | 336.9 | 24.17 s | 3.95 | 58 / 33 | 56.9% |
| smoke | 2 | 8,143 | 306.8 | 26.54 s | 2.79 | 47 / 39 | 83.0% |
| full (~20k/slot) | 1 | 20,017 | 417.9 | 47.90 s | 2.76 | 234 / 137 | 58.5% |
| full | 2 | 20,017 | 415.6 | 48.22 s | 4.24 | 227 / 141 | 62.1% |

Wall time for the full 2-slot phase: **142,037 ms**. Aggregate decode = 512 tokens / 142.037 s ≈ **3.6 tok/s**; aggregate prefill ≈ **833 tok/s** across two slots. Per-slot numbers are not additive per-request latency: both slots waited ~48 s for prefill.

### 2.2 Why prefill is ~416 tok/s and decode is ~3–4 tok/s

The core is **arithmetic intensity**, not model quality:

- Prefill processes a batch of ~20k tokens. The engine loads each weight once (or a few times) and performs ~20k dot-product/attention operations per weight. Arithmetic intensity is high; the GPU/CPU can be compute- or bandwidth-efficient per token.
- Decode processes **one token per step**. Every weight that participates must be read again. With a MoE model, the routed experts dominate that read. If the experts live in host RAM and are streamed per token, decode is limited by memory bandwidth, not by GPU compute.
- :8081 explicitly puts all MoE experts on CPU (`-cmoe`) and PLE on CPU (`-ot .ple_.*=CPU`), with 2 slots. The 5600X has 6 physical cores / 12 logical; 10 threads are used. DDR4-3200 dual-channel provides roughly tens of GB/s, not hundreds. At 3–4 tok/s, the per-token expert traffic is already at or near sustainable bandwidth. Hyperthreads and extra threads do not create more DRAM bandwidth; they add contention.
- :8082 keeps the dense weights resident on GPU and a **6.97 GiB expert cache** in VRAM, with ~96% hit. Only misses stream from the CPU pool/PCIe. That is why :8082 reaches ~74 tok/s median. The remaining misses and the 1.77 GiB dense read per token still consume VRAM bandwidth, but the expensive CPU expert stream is mostly bypassed.
- The 2-slot :8081 bench compounds this: two requests share the CPU pool, PCIe, and any limited VRAM expert cache. Per-slot throughput collapses; the per-slot rates sum to ~7 tok/s, but wall-clock aggregate is only ~3.6 tok/s (512 tokens / 142 s) because the slots finish at different times. This is a concurrency/offload stress test, not a single-user interactive result.

**What the bench does and does not prove:**

- It proves the CPU-offloaded, 2-slot path is slow and that prefill is memory/transfer-bound.
- It does **not** prove Strata is optimal, because the configs differ (engine, quant, context, slots, expert placement, MTP settings, prefix cache).
- It does **not** prove 416 tok/s is interactive; 20k tokens at 416 tok/s is a 48 s TTFT.
- It does **not** measure task success, tool accuracy, or compression correctness. Speed alone is not the objective.

### 2.3 Other bottlenecks and non-bottlenecks

| Area | Finding | Implication |
|---|---|---|
| MTP / speculative decoding | :8081 bench uses MTP n-max 2; acceptance 56.9–83.0% (full 58.5–62.1%). :8082 logs 58–72%. Drafting costs compute/CPU; at 3–4 tok/s it may offset savings. | A/B spec on/off and n-max 1/2/3 on identical prompts. Do not assume MTP always wins on CPU-offloaded decode. |
| KV cache quantization | :8081 uses q8_0 KV; :8082 uses int8 KV. At 128K, Strata reports 1.42 GiB total elastic K/V. | KV is not the main lever at this context. k8v4 may free ~0.5 GiB for experts; q4_0 risks long-doc quality. Test k8v4 only if VRAM/expert-cache pressure is real. |
| Flash attention | :8081 `-fa on`; Strata uses fused/prompt paths. | FA helps attention/prefill; it does not remove per-token weight reads. Test once, not as a primary lever. |
| Batch / microbatch | :8081 `--parallel 2` is concurrency, not microbatch. Prefill uses large logical batches (b=8192/ub=2048 in community data). | Single user: 1 slot. Multiple agents: continuous batching; accept per-slot latency drop. The 2-slot bench is a concurrency test. |
| CPU threading | :8081 `--threads 10`; Strata 5 workers + host (6 logical) + aux 6 off. | Decode is memory-bound; 10 threads is not automatically better. Test 4/5/6 pool workers and 6/8/10 llama threads; measure both prefill and decode. Avoid saturating all 12 logical CPUs. |
| NUMA / memory mapping | Single socket; no NUMA. Strata maps experts/page cache; PLE direct read; token embedding pinned/mapped. | Pinning/mlock may reduce startup/miss latency; it will not raise steady-state DRAM bandwidth. Test `mlock`/page-lock and `STRATA_ADAPT_*` if misses are high. |
| NVMe vs RAM | Experts are in OS page cache after warm-up; PLE is read directly; NVMe keeps the SSD awake. | NVMe is load/startup and cold-miss latency, not steady decode. 64 GB RAM is enough to cache the working set; no need to stream from disk for interactive use. |
| Multi-GPU / asymmetric placement | QEngine reports 2×3060 12 GB 2–6× faster than llama.cpp with tensor parallel; Sophia reports multi-GPU only helps when `-ncmoe 0` (model fits, no experts offloaded), ~50 tok/s; our GPU0 Ti is reserved for displays. | The 3060 Ti is not a free second compute card. A 2-card QEngine test would reassign GPU0, risk desktop stutter, and violate the current GPU policy. Not a drop-in. |
| Expert caching / LRU | Strata uses a profile-ranked, non-evicting cache with a floor and adaptive fetch. llama.cpp PR #27861 adds a GPU-resident LRU cache for host-offloaded experts: 18.9–19.1 → 21–24 tok/s with MTP, ~44 tok/s with MoE cache, ~45–50% hit (2×3090). | This is the key missing technique for :8081. Strata's profile cache is the production equivalent; do not "improve" it without an A/B. |
| Prompt caching / prefix stability | Production median prefill 1,616 vs cold 417; :8081 bench uses unique nonces to force cold. | Prefix stability is a real production win. For fair benchmarks, force cold (unique nonce) and report warm separately. Do not let a cache hit be mistaken for throughput. |
| Context depth | :8082 supports 131,072; logs show K/V growth/trim and conversation-cache cycling. | Long-context stability is a separate test: 8k/32k/64k/128k, KV trim/grow, compression correctness, memory/VRAM drift. |

**What is not the bottleneck:** model quality (the model is fixed at 4-bit minimum average weight precision), tool schemas (unless a prompt is dominated by schemas), KV at 128K, NVMe steady-state, Flash attention for decode, or batch size for a single user. Avoid spending the roadmap on those.

---

## 3. Research findings with sources

### 3.1 Primary / strong sources

| Source | What it shows | Applicability to this host | Confidence |
|---|---|---|---|
| Strata `docs/DETAILS.md` (raw) | Engine architecture: expert cache/profile, adaptive PCIe fetch, K/V growth, CPU pool/worker policy, MTP/spec-long-ctx/lookup, PLE, sm_86 switches, `pcie-frac`, `pool-workers`, `STRATA_ROUTE_PRIOR`, `STRATA_ADAPT_*`, checkpoint pool. | Directly describes the running :8082 stack (0.1.89, sm_86, 12 GiB card, ADAPT_FETCH on, 5 workers + host). | High for engine behavior; verify flags with `strata --help`. |
| Strata PR #7790 (API) | Qwen4-35B-A3B support: 40 layers, 256 experts top-8, FF 512, fused tensors, in-file MTP, qwen4 tokenizer; validation on RTX 4090 24 GB / i9-14900K / 125 GB RAM; HIP/SYCL/Metal builds; PR is closed and not merged. | Explains model geometry and engine support. It is **not** a 3060 12 GB / 64 GB benchmark. | High for geometry/support; low for this hardware performance. |
| llama.cpp issue #25859 (API) | RTX 3060 12 GB / 5600X / 32 GB DDR4 / PCIe 4.0, Qwen3.6-35B-A3B Q4_K_M, `-ncmoe 26`, pp2048/ub2048. Page-locking + stream overlap took prefill ~1143 → ~1880 tok/s (+64%), token-identical; GPU idle during prefill dropped ~42% → few %. | Same CPU/GPU class, 32 GB (we have 64), different model/quant and single-slot. Confirms prefill PCIe-copy bottleneck on the CPU-offload path; says nothing about decode. | High for the prefill mechanism; not a decode result. |
| llama.cpp issue #27171 + PR #27207 | `--fit-target` regression on Qwen3.6-35B-A3B Q4_K_M: pp2048 1265.61 → 923.45, tg256 101.00 → 87.92 across one commit; fix in flight/unmerged. | Warns that auto-fit can regress; pin `-ncmoe` explicitly when testing llama.cpp. | High as a warning; not a benchmark of this host. |
- llama.cpp PR #27861 (GPU-resident LRU expert cache) | GPU-resident LRU cache for host-offloaded MoE experts: with `LLAMA_MOE_CACHE_MAX_TOKENS=4` + spec draft n-max 3, decode 18.9–19.1 → 21–24 tok/s; with MoE cache ~44 tok/s tg, ~45–50% hit. Tested on 2×3090 / 16-core AMD. | This is the exact missing technique for :8081's CPU-offloaded path. Strata's profile cache is the production equivalent. PR merge status/default not verified here; not tested on our host. | High for the technique; medium for transferability. |
| RustingStrata `docs/BENCHMARKS.md` | RTX 3060 12 GB / Ryzen 7 7600X / 32 GB: decode after 4K prompt 80.5 tok/s (75.1–82.0) vs llama.cpp 64.4 (58.8–66.0); 4K prefill 1530 vs 1118–1122 with `-ncmoe 27`. Flags: `-cmoe --moe-cache-mib 7500 -ngl 99 -fa on -t 6 -ub 2048 -b 2048`. | A pure-Rust engine reports ~80 tok/s on a 3060 12 GB, close to our 74 median, but on a 7600X/32 GB and a different quant/setup. Not a drop-in. | Medium; vendor/community benchmark, different CPU/RAM. |
| Castoff995 / community llama.cpp data | RX 9070 XT 16 GB / Windows / Vulkan / Qwen3.6-35B-A3B Q4_K_M: 48.5k prompt 1565.65 prefill + 42.18 decode; 121,269 tokens 1006.02 + 36.75. `-ncmoe 20` = 42.18, 19 = 35.33; sharp fit cliff. | Shows `ncmoe` is a fit boundary, not monotonic; batch/ubatch and KV type matter. Different GPU (16 GB RDNA4), not 3060. | Medium; useful for method and cliff warning. |
| Sophia-Thickums / llama.cpp discussion | 2×16 GB AMD cards, Qwen3-30B-A3B Q4_K_M, `-ncmoe 0` split ~9.6/9.2 GB: prefill ~700 t/s @1.9k, 317 @10.2k, decode ~50 t/s (33 at 10k), 16K q8 KV + FA. Multi-GPU only helps when the model fits and no experts are offloaded. | Supports the policy: 2 cards help only with full residency; otherwise PCIe/CPU offload dominates. Different cards/model. | Medium-high for the principle. |
- **Betelgeuse** — C++ engine based on llama.cpp, Qwen4 GGUF, host-backed NVFP4 KV (BasinKV) up to 512K on 12 GB, DFlash-2, Inkling 2 Mini, Linux x86-64 NVIDIA SM86 / driver 580+, no sudo, install script. | Potential specialist for 12 GB / long context / low RAM; the README markets "less hardware," but the exact RAM target is not stated in the excerpt. No independent 3060 12 GB data found. Young project. | Medium for features; low for our performance. |
| bpx03/QEngine README + field report + Reddit | C++/CUDA engine for RTX 3000/4000/5000; 1×24 GB for Qwen4-35B-A3B (8–16 GB slower), 46 GB checkpoint, 60 GB disk, CUDA 13.1, 32 GB RAM (64 recommended); ~490 tok/s on 3090; 1M context needs 2×24 GB; 2×3060 12 GB field report and Reddit 2–6× vs llama.cpp with tensor parallel / DFlash2 / n-gram. | Relevant to a 2×12 GB AI setup, not our 12 GB + display-Ti policy. Requires reassigning GPU0 and testing desktop stutter; Podman/Docker path unverified (mission forbids Docker over Podman). Young project (v2.7.0). | Medium for community reports; low for our exact policy. |
| localmodel.run / model cards | Qwen4-35B-A3B Q4_K_M ~30.64 GB file, ~32.8 GB at 4K; Q8_0 ~45.64 GB / ~47.8 GB. | Sanity check for model sizes; not a performance claim. | High for size. |

### 3.2 Promising but not widely adopted (treat as hypotheses until measured)

- **Profile-ranked, non-evicting expert cache with a floor and adaptive PCIe fetch** (Strata). Most systems use LRU/fixed caches; a routing-frequency profile plus a floor and `pcie-frac` tradeoff is more sophisticated. It is already working at 96% hit; the question is whether tuning `pcie-frac`, fill-ahead, or the floor helps.
- **GPU-resident LRU cache for host-offloaded MoE experts** (llama.cpp PR #27861). Directly targets the :8081 weakness. If :8081 must stay as the execution lane, backport or use a build with this cache; expect a meaningful decode gain, but validate on 3060 12 GB / 5600X / 64 GB.
- **Page-locked host expert weights + stream overlap for H2D copies** (llama.cpp #25859). Prefill-only; +64% prefill on a 3060/5600X/32 GB setup. Does not fix decode. Useful for long-prompt prefill/TTFT, not for chat token generation.
- **Long-context-only MTP / spec-long-ctx and n-gram lookup drafting** (Strata). Drafting different in long context is sensible; `--lookup-max-t 12` is niche. Test whether it improves acceptance without hurting short-context latency.
- **Host-backed NVFP4 KV (BasinKV) and 512K on 12 GB** (Betelgeuse). Attractive if 512K context is a hard requirement; but it targets lower host RAM and a young codebase. Test only with a clear long-context acceptance criterion.
- **Tensor-parallel 2×12 GB with tensor parallel / DFlash2 / n-gram pinning** (QEngine). The community 2–6× reports are for two 12 GB cards, not a 12 GB + display Ti. It would require changing the GPU policy. Revisit only if the desktop-stutter and Podman/native path are validated.
- **Pure-Rust engine (RustingStrata)** with `--moe-cache-mib` and CUDA/Vulkan/HIP. ~80 tok/s on a 3060 12 GB is close to Strata's 74; it may offer a simpler or lower-overhead path. Different CPU/RAM and quant; not a drop-in. Worth a side-by-side only if Strata tuning plateaus.

### 3.3 Claims to distrust / not rely on

- "3060 = new 3090" / 90–113 tok/s tweets: usually smaller/dense models, different quant/context, or 2-card setups. Not this 35B-A3B with 20B-class experts and CPU offload.
- "MTP always gives 1.5–2×" on CPU-offloaded decode: drafting costs CPU/GPU; acceptance 56–83% in the bench. It may help prefill or short prompts, not always decode.
- "QEngine is 2–6× faster" without specifying 2×12 GB, tensor parallel, DFlash2, and the llama.cpp baseline. On one 12 GB card, QEngine's own docs say 8–16 GB is slower.
- "Betelgeuse runs 512K on 12 GB" as a general claim: the README markets it; verify with the exact model, quant, KV bits, context, and hardware. No independent 3060 12 GB data here.
- Any number from a different GPU/CPU/RAM or a different quant presented as this host's result.

---

## 4. Comparison of promising alternatives

| Engine / path | Fit for 3060 12 GB + 64 GB RAM | Evidence | Maturity / risk | Verdict |
|---|---|---|---|---|
| **Strata :8082 (current)** | Best fit: 12 GB VRAM, 64 GB RAM, 128K, expert cache 6.97 GiB, int8 KV, native MTP, PLE, CPU expert pool. | Live: 489 requests, median 74.0 decode, 1,616 prefill, 96% hit, 58–72% MTP. | 0.1.89, actively tuned; docs/flags complex; some drift. | **Keep as primary.** Tune with A/B, don't replace. |
| **llama.cpp :8081 / OpenJarvis** | Good for execution/bench; CPU offload makes interactive decode weak. | Live bench: 2.76–4.24 per slot with `-cmoe`, 2 slots, 20k prompts; prefill 416. PR #27861 LRU cache and #25859 overlap are promising fixes. | Mature engine; this deployment is a custom offload path; `--fit-target` regression risk if auto-fit used. | **Keep as isolated execution/bench lane.** Do not make it primary. Consider LRU/overlap if it must serve interactive traffic. |
| **Betelgeuse** | 12 GB / low host RAM / 512K / BasinKV / DFlash-2. Our 64 GB is more than its target; may not exploit it. | README features; no independent 3060 12 GB data. Young, llama.cpp-based, SM86/driver 580+. | Early; unknown Qwen4 fused/MTP compatibility; maintenance risk. | **Test only if 512K/long-context is a hard requirement.** Not primary. |
| **QEngine** | 1×24 GB or 8–16 GB slower; 2×12 GB with tensor parallel 2–6× vs llama.cpp; 1M context needs 2×24 GB. | Vendor 3090 490 tok/s; community 2×3060 2–6×; field report 2×3060 2×512K. | Young (v2.7.0); 46 GB checkpoint; CUDA 13.1; Podman/native path unverified; requires GPU0 reassignment for 2-card. | **Not recommended under current GPU policy.** Revisit only if 2-card AI is accepted and desktop stutter/Podman are validated. |
| **RustingStrata** | 3060 12 GB / 7600X / 32 GB; 80.5 decode vs 64.4 llama.cpp; 1530 prefill. Pure Rust, CUDA/Vulkan/HIP. | Vendor/community benchmark; different CPU/RAM/quant; not this host. | Young/emerging; unknown Hermes/OpenAI compatibility; maintenance. | **Side-by-side option if Strata plateaus.** Not a primary replacement without a full task suite. |
| **Other / cloud / API** | Violates local-first/no-cloud constraint. | — | — | **Reject.** |

**Conclusion:** no replacement is justified by current evidence. Strata wins on fit, live measured behavior, and integration. The only credible challenger for interactive decode is a better expert-cache/overlap implementation (PR #27861) or a pure-Rust engine with a full task suite; both need A/B on this host before promotion.

---

## 5. Recommended target architecture

### 5.1 Topology

```text
Hermes Agent
  ├─ primary: Strata :8082 (GPU 1, 12 GB, 128K, int8 KV, profile expert cache, spec 2/3 TBD)
  │             ├─ Qwen4-35B-A3B compact + PLE + MTP
  │             └─ CPU expert pool (5 workers + host; aux on demand)
  ├─ fallback: Gemma (only if configured; :8080)
  └─ execution: OpenJarvis :8081 (GPU 0, 8 GB, llama.cpp, 2 slots max)
                └─ computer-use / browser / terminal / offline A/B

GPU 1 (3060 12 GB): primary inference only
GPU 0 (3060 Ti 8 GB): desktop/compositor + OpenJarvis only when explicitly needed
RAM: experts/pinned ~20 GiB + conversation cache 13 GiB + KV/streaming ~1.4 GiB
     + OpenJarvis ~21 GiB only when running + OS/desktop ~8–12 GiB
NVMe: models/logs/benchmarks; no weight streaming for interactive use
```

### 5.2 Concrete recommendations

1. **Primary inference: Strata :8082.**
   - Keep `--expert-cache auto`, `--kv int8`, `--kv-grow`, `--prefill 4096`, `--ple-io direct`, `--vision` (CPU).
   - A/B `--spec 2` vs `--spec 3` vs `--spec 4` (live is 3; profile says 2). Measure TTFT, decode, acceptance, and task quality.
   - A/B pool workers 5 (default) vs 6; `pcie-frac` 0.25 / 0.55 / 1.0; prefill chunk 2048 / 4096 / 8192; KV int8 vs k8v4 if VRAM pressure is real.
   - Do not change `--max-context` below 128K for deep work; test 64K only as a latency/memory comparison, not a silent downgrade.
   - Keep the 1,573-slot floor and 256-pair fill-ahead unless A/B shows a gain; the floor protects K/V room as context grows.
2. **Hermes on :8082.**
   - Keep `context_length: 125,000`, `max_tokens: 131,072`, temperature 0.6, top_p 0.95, top_k 20, reasoning high, vision CPU.
   - Compression: keep 0.75/0.20 initially; test 0.65–0.70 for agentic long tasks with a compression-correctness suite. Keep `protect_last_n: 20`, `min_tail_user_messages: 3`, `max_attempts: 3`.
   - `checkpoint_required: false` is acceptable only because filesystem snapshots/tool checkpoints provide recovery. If a v2 checkpoint-capable memory provider is added, consider enabling it; otherwise the gate will block compaction.
   - Trim toolsets per task/session. The CLI has 18 toolsets; loading all by default increases schema/prompt cost. Use `hermes chat --toolsets ...` or platform-specific composition. Measure tokens/TTFT on a fixed task before and after.
   - Use `memory-wiki`/Obsidian for durable notes, a task journal for state, and skills for procedures. Use `delegation` only for execution-heavy subtasks; avoid a second full model loop for the same prompt.
   - Add a deterministic verifier for each task class (tests, diff review, artifact hash, schema validation) and a separate verifier prompt/model for high-stakes steps.
3. **OpenJarvis :8081.**
   - Keep it isolated from :8082. It is GPU0/display-lane and uses ~21 GiB RAM + 10 CPU threads; running it concurrently can perturb Strata's 5-worker pool and RAM headroom.
   - Stop it before :8082 benchmarks or production load tests. If it is not actively used for computer-use, stop it to free GPU0 (4.67 GiB) and RAM.
   - If it must serve interactive traffic, apply the GPU-resident LRU expert cache (PR #27861) or overlap/page-lock fixes (#25859) and A/B against :8082. Do not assume the current `-cmoe` path is competitive.
   - Use it for execution, not duplicate planning. Hermes should send a task packet and accept structured results; OpenJarvis should not run a second full agent loop on the same request unless the task explicitly requires multi-step execution.
4. **GPU policy.**
   - GPU 1 (3060 12 GB) = primary inference. GPU 0 (3060 Ti 8 GB) = displays + optional OpenJarvis/vision with strict budget. Do not pool the two cards as one VRAM pool.
   - A 2×12 GB QEngine experiment requires reassigning GPU0 and a desktop-stutter test (frame times, compositor, display refresh). Do not do it as a casual benchmark.
5. **Voice.**
   - Output: Piper TTS (CPU) is the base. Keep it local and low-footprint.
   - Input: add faster-whisper (small/base, int8, CPU) or whisper.cpp with Silero VAD. Start with push-to-talk for reliability; add always-on VAD and barge-in only after measuring WER, latency, false triggers, and CPU cost. Do not put STT/TTS on GPU1; GPU0 is display.
   - Target: wake/PTT → VAD endpoint → ASR → Hermes turn → TTS; barge-in cuts TTS and starts a new turn. Measure TTFA (voice→first audio), interruption latency, and WER on the user's voice/accent/noise.
6. **Screen / vision.**
   - Use Strata CPU vision for occasional screenshots/document understanding; use Tesseract/OCR for text-heavy screens.
   - Continuous screen understanding is not a CPU path. If a small VLM is needed, run it on GPU0 with a hard VRAM/CPU budget and only during active vision tasks; do not co-locate it with the 12 GB primary. Measure desktop impact and model accuracy.
7. **Computer-use / browser / terminal.**
   - OpenJarvis/Playwright for browser; Hermes terminal/file for local operations. Use snapshots/allowlists/approvals for destructive actions; action budgets; dry-run; audit log; rollback.
   - Do not give an unrestricted autonomous shell to a planner. Separate planning from execution; require verification before "done."
8. **Memory / persistence.**
   - Obsidian vault at `/var/home/nacho/Desktop/Mariner` as human-readable memory; FTS5/SQLite or similar for retrieval; task journal (JSONL/SQLite) for state/checkpoints; skills repo in Git for procedures and regression tests.
   - Handoff summaries at task boundaries; retrieval before context stuffing; no vector DB until measured need.
9. **Monitoring / self-diagnostics.**
   - `nvidia-smi` (VRAM/util/clocks/power/temp), Strata log metrics (decode/prefill/acceptance/cache hit), RAM/available, disk, systemd timers.
   - Alerts: VRAM >95%, decode <X for a sustained window, compression failure, KV trim/grow anomalies, process restarts, RAM headroom <8 GiB.
10. **Scheduled/proactive.**
    - Systemd timers for infrastructure checks, logs, backups, memory sweeps, benchmark windows. Hermes cronjob for agentic reminders. No autonomous outward actions; explicit triggers and quiet hours.

### 5.3 RAM budget (why concurrency is tight)

| Component | :8082 only | :8082 + :8081 |
|---|---:|---:|
| Strata pinned/expert working set | ~20 GiB | ~20 GiB |
| Conversation cache | 13.0 GiB | 13.0 GiB |
| KV/streaming/paging | ~1.5 GiB | ~1.5 GiB |
| OpenJarvis llama.cpp | 0 | ~21 GiB |
| OS/desktop/compositor | 8–12 GiB | 8–12 GiB |
| Headroom / page cache | ~10–15 GiB | ~2–6 GiB (tight) |

The live `free` shows ~37 GiB used, ~40 GiB buff/cache, ~24 GiB available with :8081 running. It fits, but headroom is small. This is another reason to stop :8081 before :8082 benchmarks or long tasks.

---

## 6. Prioritized optimization roadmap

### Phase 0 — Reconcile, snapshot, isolate (no production change)

- Update docs to live values: :8082 primary, 128K, spec 3, 13,056 MiB, compression 0.75; correct Agent Zero → OpenJarvis; correct :8080/8082 drift.
- Snapshot configs/profiles/logs and record SHA-256; tag a Git branch; verify rollback.
- Decide :8081 policy: stop for benchmarks, or keep only for explicit execution. If kept, document CPU/RAM interference with :8082.
- Build the benchmark harness and task suite; do not run A/B on :8082 without a shadow port or approved window.
- **Acceptance:** docs consistent; backups verified; :8081 isolated/stopped; harness can run a smoke test; no production change.

### Phase 1 — Strata A/B (shadow port or approved maintenance window)

Matrix (one factor at a time, baseline = live spec 3 / 5 workers / pcie 0.00 / prefill 4096 / int8 KV / 128K):

| Factor | Values | Why |
|---|---|---|
| Spec / MTP | off, 2, 3, 4 | Live is 3; profile says 2. Measure acceptance and TTFT/decode. |
| Pool workers | 4, 5, 6 | CPU expert pool; don't saturate 12 logical. |
| `pcie-frac` | 0.25, 0.55, 1.0 | PCIe 26.3 GB/s vs DDR4; balance PCIe vs CPU expert compute. |
| Prefill chunk | 2048, 4096, 8192 | Prefill/TTFT vs memory/cache. |
| KV | int8 (baseline), k8v4 | Free VRAM for experts if needed; quality check. |
| Context | 64K vs 128K | Latency/memory vs deep-work capability; not a silent downgrade. |
| Slots | 1 vs 2 | Single-user latency vs aggregate; 2-slot is not the interactive target. |

Metrics: TTFT p50/p95, decode p50/p95, prefill, VRAM peak/free, RAM available, MTP acceptance, cache hit, task success, tool-call accuracy, compression correctness. Run 3 reps, cold and warm, unique nonces, temp 0, 256–1024 output tokens; include 1k/8k/32k/64k/128k prompts.

**Acceptance:** no task-quality regression; ≥5% decode gain or ≥10% TTFT gain for a 1k–8k interactive prompt; VRAM ≤95%; RAM headroom ≥8 GiB; rollback <5 min. If no factor clears the bar, keep the baseline and document why.

**Rollback:** stop shadow/new; start old profile; verify `/v1/models`, health, 10 smoke requests, one real task. Model assets unchanged.

### Phase 2 — Hermes architecture (tools, context, memory, skills)

- Trim toolsets per session; measure schema/token cost and tool-call accuracy on a fixed 20-task suite.
- Compression: test 0.65/0.70/0.75 with a correctness suite (key facts, tool pairing, no lost user turns, no orphaned tool calls). Keep the tail and min-user-message protections.
- Memory: Obsidian/FTS5 retrieval, task journal, handoff summaries; measure recall/precision vs full-context stuffing on long tasks.
- Skills: create/refresh procedures for benchmark A/B, git release, voice turn-taking, computer-use safety; add regression prompts/tests; promote only after N successful runs and no regressions.
- Delegation: define Hermes = planner/router/verifier; OpenJarvis = executor; no duplicate model calls. Measure end-to-end task success and tokens.
- **Acceptance:** tool accuracy ≥95%; compression key-fact recall ≥95%; no lost user turns/tool calls; ≥10% prompt/token reduction or measurable TTFT gain; no extra model calls for simple tasks.

### Phase 3 — Jarvis capabilities (voice, vision, computer-use, scheduled)

- STT/VAD: faster-whisper small/base int8 CPU + Silero VAD; push-to-talk first; barge-in later. Measure WER, TTFA, false triggers, CPU.
- Vision: CPU/OCR for occasional use; small VLM on GPU0 only if needed, with budget and desktop-impact test.
- Computer-use: snapshots, allowlists, approvals, action budgets, audit log, rollback; browser via Playwright; terminal via Hermes/OpenJarvis with separation.
- Scheduled: systemd timers + Hermes cron; proactive only with explicit triggers/quiet hours; no outward actions.
- **Acceptance:** voice turn works end-to-end; interruption latency target; WER/TTFA targets; computer-use success rate ≥ target with zero destructive-action incidents; scheduling fires reliably; logs/audit complete.

### Phase 4 — Soak / regression / rollback drill

- 24–72h soak with mixed load; 8–24h sessions with compression/trim/grow; 100-task regression suite; long-doc QA; coding tasks; tool-call accuracy; recovery after interrupted tasks; VRAM/RAM drift; crash/restart.
- **Acceptance:** no crashes/leaks; task success ≥ baseline; compression correctness ≥ threshold; rollback drill succeeds in <5 min; no silent context/quality downgrade.

### Phase 5 — Promotion decision

- Promote only if Phase 1/2/4 pass and the change is justified by measured task success, not just tok/s. Otherwise keep baseline and record the negative result.
- If promoting, update docs/GIT_STATUS, run a 30-minute canary, then a 24-hour observation. Keep the old profile for instant rollback.

**Do not:** Docker over Podman; pool GPUs; go below 4-bit average weight precision; silently downgrade context; change production during research; claim unverified results; create a competing primary inference server without a tested reason.

---

## 7. Reproducible benchmark plan

### 7.1 Harness rules

- Use the existing :8081 harness pattern (`/tokenize`, `/v1/completions` or `/v1/chat/completions`, server `timings`, VRAM sampler, explicit PID waits, unique nonces). Adapt it for :8082 with Strata's OpenAI-compatible timing fields and engine log lines.
- For each config: cold restart (clean KV) and warm (prefix cache) separately; 3 reps; exclude the first request; report median/p95; record GPU clocks/power/temp, RAM, and the exact command line.
- Force cold with a unique nonce; do not let a cache hit masquerade as throughput. Report warm separately.
- Use temp 0, fixed max tokens (256 for throughput, 1024 for quality), fixed prompt sizes (1k/8k/32k/64k/128k), and both short and long document QA.
- Separate **synthetic throughput** from **agentic task performance**. A tok/s win that lowers task success is a loss.

### 7.2 Config matrix (exact flags to use/change)

**Live :8082 baseline (from process):**
`--serve --pack .../pack --native .../Compact.gguf --native-dense-gguf .../Compact.gguf --ple-gguf .../Qwen4-35B-A3B-PLE-Q4.gguf --expert-profile .../profile.bin --ple-io direct --expert-cache auto --kv-grow --prefill 4096 --kv int8 --vision --max-context 131072 --conversation-cache-mib 13056 --mtp .../rt --spec 3 --spec-long-ctx 3072 --lookup-max-t 12`

A/B changes:
- `--spec 2` / `--spec 4` (and `--spec 0`/off if supported) with matching `--spec-long-ctx`.
- `--kv k8v4` or the engine's k8v4/k4v0 variant (confirm in `strata --help`); keep int8 as baseline.
- pool-worker flag (`--pool-workers N` or the engine's equivalent; confirm name) at 4/5/6.
- `--pcie-frac 0.25` / `0.55` / `1.0`.
- `--prefill 2048` / `4096` / `8192`.
- `--max-context 65536` vs `131072` (only for comparison; do not silently downgrade deep work).
- 1 slot vs 2 slots (separate shadow ports/processes; do not run both on the same GPU without isolation).

**Live :8081 baseline (from process):**
`llama-server -m .../Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf --host 0.0.0.0 --port 8081 --jinja -ngl 99 -cmoe -ot .ple_.*=CPU --moe-cache-fit --ctx-size 65536 --parallel 2 --kv-unified -fa on -ctk q8_0 -ctv q8_0 --spec-type draft-mtp --spec-draft-n-max 2 --cache-reuse 256 --threads 10 --no-webui`

A/B changes:
- `-cmoe` vs `--moe-cache-fit` alone / `-ncmoe` explicit values; pin the number, avoid `--fit-target` (see #27171).
- `--parallel 1` vs 2 vs 4; measure per-slot and aggregate.
- `--spec-draft-n-max 1/2/3` and spec on/off; measure acceptance and net tok/s.
- `--cache-reuse 0/256` for cold/warm; unique nonces for cold.
- `-ctk/-ctv q8_0` vs q4_0/k8v4 if testing KV; quality check.
- If PR #27861 is available/backported: `LLAMA_MOE_CACHE_MAX_TOKENS=4`, `--spec-draft-n-max 3`, and compare 18.9–19.1 → 21–24 tok/s expectations on this hardware.
- If page-lock/overlap fork (#25859) is available: prefill-only A/B; expect +64% prefill, not decode.

### 7.3 Task suite (synthetic vs agentic)

Synthetic throughput: prefill/decode at context depths, TTFT, VRAM/RAM, MTP acceptance.

Agentic tasks (each with deterministic verifier):
1. Code repair: failing test → patch → tests pass; count tool calls/tokens/time.
2. Repo search: answer a question requiring 3+ files/rg; verifier checks citations/answer.
3. File edit: apply a patch, run formatter/linter/tests, diff review.
4. Terminal operation: create/run/clean a sandbox task; verify exit state; no destructive actions.
5. Browser: fill/form or extract from a local page; verifier checks DOM/result.
6. Long-document QA: 32k/64k/128k context; verifier checks key facts and citations.
7. Memory recall: retrieve a fact from Obsidian/task journal after compression; verifier checks fact.
8. Compression correctness: force compression; verify key facts, tool pairing, no lost user turns.
9. Interrupted-task recovery: kill mid-task; resume; verify idempotent completion.
10. Multi-step delegation: Hermes → OpenJarvis executor → verification; verify no duplicate model calls.

**Acceptance thresholds (targets, not results):** tool-call accuracy ≥95%; multi-step completion ≥90%; compression key-fact recall ≥95%; no lost user/tool turns; recovery succeeds 100% in the drill; coding tasks pass their verifiers; long-session stability no leaks/crashes. Adjust after baseline, but do not move thresholds down to accept a regression.

### 7.4 Metrics definitions

- **TTFT** = time from request send to first output token (include prompt processing; report cold/warm).
- **Prefill tok/s** = prompt tokens / prompt-eval time (per slot; report aggregate for multi-slot).
- **Decode tok/s** = output tokens / generation time (per slot; report aggregate).
- **MTP acceptance** = accepted draft tokens / draft tokens (and per-round distribution).
- **VRAM/RAM** = peak and free at steady state; headroom = total − peak − OS/desktop reserve.
- **Task success** = verifier pass, not model self-report.
- **Token cost** = prompt+completion tokens and model calls per task.

### 7.5 Minimal harness sketch (adapt, do not blindly run)

```python
# Pseudo: one request, parse server timings, sample VRAM, repeat.
import json, time, urllib.request

def ask(url, prompt, max_tokens=256, temperature=0):
    payload = {"model": MODEL, "prompt": prompt, "max_tokens": max_tokens,
              "temperature": temperature, "stream": False}
    t0 = time.time()
    req = urllib.request.Request(url + "/v1/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1200) as r:
        d = json.load(r)
    t1 = time.time()
    t = d.get("timings", {})
    return {
        "wall_s": round(t1 - t0, 3),
        "prompt_n": t.get("prompt_n"), "prompt_ms": t.get("prompt_ms"),
        "prefill_tps": t.get("prompt_per_second"),
        "predicted_n": t.get("predicted_n"), "predicted_ms": t.get("predicted_ms"),
        "decode_tps": t.get("predicted_per_second"),
        "draft_n": t.get("draft_n"), "accepted": t.get("draft_n_accepted"),
        "usage": d.get("usage"),
    }
```

Use the existing :8081 script for the 2-slot/concurrency case; add a Strata-specific script for :8082 with the same discipline (explicit waits, VRAM sampler, unique nonces, cold/warm separation).

---

## 8. Safe implementation plan, backups, rollback

### 8.1 Principles

- No production changes during research. :8082/:8080/:445/:8742/DP-3/4 remain hands-off.
- Every change has a backup, a canary/shadow, a test, and a rollback.
- Do not replace working components without evidence; do not create a competing primary inference server.
- Preserve model assets, configs, backups, and the Git workflow: validate, review, scan, commit, push, verify remote, update GIT_STATUS.

### 8.2 Backups

- Copy `/var/home/nacho/.local/state/strata/launch/*.json`, Hermes `config.yaml`/relevant state, OpenJarvis `config.toml`, systemd units, and current logs to a timestamped backup under `/var/srv/data/backups/` (or the repo's `backups/` if not runtime state). Record SHA-256.
- Git: branch off `main`, commit only the new docs/config changes, review diff, scan for secrets, commit, push, verify `origin`, update `GIT_STATUS.md`. Do not commit runtime state/model weights.
- Model assets: keep existing GGUF/pack/PLE/profile files; do not delete old quant/packs until a new one passes. Disk is ample (~878 GiB free).
- Bazzite/OS: configs in home need separate backups; OS rollback via `rpm-ostree` only if the OS itself changes. Do not use OS rollback as a substitute for config rollback.

### 8.3 Canary / promotion

1. **Shadow:** start a second Strata on an unused port (:8083) with the same model and candidate flags, or use a separate process/port if supported. Do not point Hermes at it. Send synthetic requests only.
2. **Compare:** TTFT/decode/VRAM/RAM/acceptance vs :8082; run the task suite on both; require no quality regression and the Phase 1 threshold.
3. **Canary:** if approved, point Hermes at the new config for a short canary (e.g., 30 min / a fixed task set) while keeping the old profile ready. Monitor errors, latency, tool success, compression, VRAM/RAM.
4. **Promote:** only if canary passes. Update docs/GIT_STATUS. Keep the old profile/process for instant rollback.
5. **Rollback:** stop new, start old profile/process, verify health/models/10 smoke requests/one real task. Target <5 min. For Hermes, restore the config backup and restart; for :8081, stop/start the old container; for OS, use `rpm-ostree rollback` only if needed.

### 8.4 Blast radius

- GPU1 (3060 12 GB) for Strata; GPU0 (Ti) for display/OpenJarvis only. No GPU pooling.
- :8082 hands-off except approved shadow/canary; :8080/:445/:8742/DP-3/4 untouched.
- :8081 separate; stopping it frees GPU0/RAM but may break active OpenJarvis execution. Coordinate.
- Do not run :8081 and :8082 benchmarks concurrently; CPU/RAM contention invalidates results.

---

## 9. Acceptance criteria by phase

| Phase | Pass criteria | Fail action | Evidence |
|---|---|---|---|
| 0 Reconcile | Docs/live consistent; backups verified; :8081 isolated/stopped; harness smoke passes | Stop and fix; no A/B | Diff, hashes, health, harness log |
| 1 Strata A/B | No quality regression; ≥5% decode or ≥10% TTFT gain for 1k–8k; VRAM ≤95%; RAM headroom ≥8 GiB; rollback <5 min | Keep baseline; document negative | 3 reps, p50/p95, task suite, logs |
| 2 Hermes | Tool accuracy ≥95%; compression recall ≥95%; no lost turns; ≥10% token/TTFT gain or measured benefit; no duplicate calls | Revert config/feature | Task suite, token logs, compression checks |
| 3 Jarvis | End-to-end voice/vision/computer-use/scheduled work; interruption/WER/TTFA targets; safety incidents 0 | Disable the capability; keep fallback | Functional tests, audit log, desktop-impact check |
| 4 Soak/regression | 24–72h no crashes/leaks; 8–24h sessions stable; task success ≥ baseline; recovery 100%; rollback drill <5 min | Roll back; extend soak | Logs, metrics, recovery report |
| 5 Promotion | All above + measured task-success justification + canary/observation | Keep old; document | Canary report, GIT_STATUS, remote verify |

**Global non-negotiables:** 4-bit minimum average weight precision; no silent context downgrade; no claim without verification; all experiments reversible; no production changes during research; no Docker over Podman; no GPU pooling; no cloud LLM APIs.

---

## 10. Verified vs hypothesis vs untested

### Verified on this host / from live config or logs

- :8082 Strata 0.1.89, sm_86, 128K, int8 KV, prefill 4096, expert-cache auto, 6,293 slots / 6.97 GiB, profile 10,240 pairs, 5 pool workers + host, aux 6 off, PCIe 26.3 GB/s / `pcie_frac 0.00` (live; default 0.55), MTP spec 3 / long-ctx 3,072 / lookup 12, 13,056 MiB conversation cache.
- :8082 log: 489 requests; decode min 23.9 / median 74.0 / mean 74.66 / max 135.4; prefill min 9.0 (cold/error) / median 1,616.2 / mean 1,417.2 / max 2,483.5.
- :8081 bench: 2 slots, 2 × 20,017 prompt, 256 output; prefill 417.9 / 415.6; decode 2.76 / 4.24; TTFT 47.90 / 48.22 s; draft 234/137 and 227/141; wall 142.037 s; aggregate decode ~3.6 tok/s.
- :8081 flags: `-ngl 99 -cmoe -ot .ple_.*=CPU --moe-cache-fit --parallel 2 --kv-unified -fa on -ctk q8_0 -ctv q8_0 --spec-type draft-mtp --spec-draft-n-max 2 --cache-reuse 256 --threads 10`.
- Live VRAM: :8082 11,140/12,288 MiB, 790 free, 98% util; :8081 4,674 MiB compute on GPU0, 7,136/8,192 total, 726 free; RAM ~37 used / ~40 buff/cache / ~24 available.
- Hermes: :8082, 125,000 context, 131,072 max tokens, compression 0.75/0.20, protect last 20, min tail 3, max attempts 3, checkpoint_required false; 18 CLI toolsets; skills/memory-wiki/delegation/code_execution/computer_use/cronjob/session_search/tts present.
- OpenJarvis 1.0.4 at `/var/srv/data/ai/openjarvis`; Agent Zero absent.
- No STT/VAD found; Piper TTS present; Strata vision CPU-only.
- Docs drift: architecture/profile say 8080/65,536/spec 2/compression 0.50; live is :8082/131,072/spec 3/compression 0.75.

### Hypotheses (plausible, not measured here)

- Spec 2 vs 3 vs 4 will change acceptance/TTFT/decode by a measurable amount; the optimum may be task-dependent.
- 6 pool workers may improve CPU expert throughput; 4 may improve system headroom.
- Lower `pcie-frac` may reduce PCIe copies if CPU compute is faster than 26.3 GB/s for the routed misses; higher may offload more to PCIe.
- k8v4 KV may free ~0.5 GiB and improve expert-cache fit; quality impact is small but unverified.
- Page-lock/overlap (#25859) may improve prefill/TTFT on :8081; it will not fix decode.
- GPU-resident LRU expert cache (#27861) may improve :8081 decode materially; not tested on 3060 12 GB / 5600X / 64 GB.
- QEngine 2×12 GB may be 2–6× faster than llama.cpp in community reports, but not on our 12 GB + display-Ti policy; single-12GB may be slower.
- Betelgeuse may support 512K on 12 GB with BasinKV; no independent data.
- RustingStrata may offer ~80 tok/s on a 3060 12 GB; different CPU/RAM/quant, not a drop-in.
- STT/VAD push-to-talk can meet latency targets; barge-in and always-on need measurement.
- CPU vision can handle occasional screenshots but not continuous screen understanding.

### Untested / no data

- Any end-to-end Jarvis voice/computer-use/vision workflow on this host.
- 24–72h soak, 8–24h sessions, compression correctness, recovery after interruption, tool-call accuracy, coding benchmark pass rates.
- QEngine/Betelgeuse/RustingStrata on this exact host with this exact model/quant/context.
- 2×12 GB QEngine with GPU0 reassigned and desktop-stutter measured.
- Podman/native compatibility for QEngine (mission forbids Docker over Podman).
- Long-context 512K on Betelgeuse; 1M context on QEngine (requires 2×24 GB).
- Dynamic toolsets / prompt-cache savings in Hermes (not measured).

---

## Appendix A — Sources

- Strata `docs/DETAILS.md`: https://github.com/Niko1221/Strata/blob/main/docs/DETAILS.md (raw: https://raw.githubusercontent.com/Niko1221/Strata/main/docs/DETAILS.md)
- Strata PR #7790 (Qwen4-35B-A3B support; closed, not merged): https://github.com/Niko1221/Strata/pull/7790
- llama.cpp issue #25859 (offloaded-MoE prefill serial H2D; page-lock + overlap +64%): https://github.com/ggml-org/llama.cpp/issues/25859
- llama.cpp issue #27171 (`--fit-target` regression) / PR #27207: https://github.com/ggml-org/llama.cpp/issues/27171
- llama.cpp PR #27861 (GPU-resident LRU expert cache): https://github.com/ggml-org/llama.cpp/pull/27861
- RustingStrata benchmarks: https://github.com/RustingStudio/RustingStrata/blob/main/docs/BENCHMARKS.md
- Betelgeuse README: https://github.com/Betelgeuse-AI/Betelgeuse/blob/main/README.md
- QEngine README: https://github.com/bpx03/QEngine/blob/main/README.md
- QEngine field report / community 2×3060 data: GitHub discussions/Reddit linked in the research notes; verify exact dates/quotes before citing in a formal doc.
- localmodel.run Qwen4-35B-A3B size/requirements: https://localmodel.run/model/qwen4-35b-a3b

## Appendix B — Exact live flags

**Strata :8082 (current process):**
`--serve --pack /var/home/nacho/.local/share/strata/Strata-data/models/qwen4-35b-a3b/main/compact/pack --native .../Compact.gguf --native-dense-gguf .../Compact.gguf --ple-gguf .../Qwen4-35B-A3B-PLE-Q4.gguf --expert-profile .../profile.bin --ple-io direct --expert-cache auto --kv-grow --prefill 4096 --kv int8 --vision --max-context 131072 --conversation-cache-mib 13056 --mtp .../mtp/rt --spec 3 --spec-long-ctx 3072 --lookup-max-t 12`

**llama.cpp :8081 (current process):**
`llama-server -m /models/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf --host 0.0.0.0 --port 8081 --jinja -ngl 99 -cmoe -ot .ple_.*=CPU --moe-cache-fit --ctx-size 65536 --parallel 2 --kv-unified -fa on -ctk q8_0 -ctv q8_0 --spec-type draft-mtp --spec-draft-n-max 2 --cache-reuse 256 --threads 10 --no-webui`

## Appendix C — Immediate next actions

1. Do not restart :8082 or change its flags. Reconcile docs to live values; snapshot configs.
2. Decide :8081: stop for benchmarks, or keep only for explicit execution. If kept, document CPU/RAM interference.
3. Build/adapt the :8082 harness; run a cold/warm smoke test with the current config (no changes).
4. A/B spec 2 vs 3 vs 4 and pool workers 5 vs 6 on a shadow port or approved window; stop at the first clear winner or after the matrix.
5. Build the 10-task suite and compression-correctness checks before any Hermes config change.
6. Add STT/VAD spike (faster-whisper small/base + Silero VAD, push-to-talk) and measure WER/TTFA/false triggers.
7. Revisit QEngine/Betelgeuse only with a specific acceptance criterion (2-card AI policy or 512K long context), not as a general swap.
8. Update `GIT_STATUS.md`, commit/push on a branch, verify remote, fast-forward `main` only after review.
