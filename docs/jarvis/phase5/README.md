# Phase 5 — Optimization Mission Report

**Mission:** Engineer a Superior Local-First Jarvis Agentic AI System
**Date:** 2026-12-28 (MST) / 2026-12-29 05:14 UTC
**Status:** Research + documentation complete. **No production changes were made.**
**Repo:** `/var/home/nacho/nacho-stack` on `main`
**Author:** Hermes Agent / Nacho (mattqbuilds)

## Bottom line

1. **The mission's 2.76–4.24 tok/s and ~416 tok/s are real, but they are the `:8081` two-slot CPU-offload benchmark, not the current `:8082` primary.** The `:8081` lane is exited (37 h). The current `:8082` is a raw `llama.cpp` 1.2.0-dev Q4_K_XL container, not Strata.
2. **Current `:8082` live log:** 240 tasks, 231 completed with final timings, 185 with at least 100 output tokens. Median decode **21.68 tok/s** (p90 34.14, mean 23.60, max 42.60); median prefill **387.67 tok/s** (p90 462.93, max 718.89); median MTP acceptance **0.75**. The 16K rung measured **702.00 tok/s prefill / 18.41 tok/s decode (31 tokens) / 26.606 s wall**; the 9.3K baseline measured **624.10 / 26.50 / 16.55 s**.
3. **The `:8081` benchmark:** 2 slots, 2 × 20,017 prompt tokens, 256 output tokens; prefill 417.9 / 415.6 tok/s; decode **2.76 / 4.24 tok/s**; TTFT 47.90 / 48.22 s; wall 142.037 s; aggregate decode ~3.6 tok/s. That is the source of the mission's 2.76–4.24 figure. It is a concurrency/offload stress test, not an interactive single-user result.
4. **Main bottleneck:** 21,240 MiB of core/PLE expert weights in pinned host RAM, a 5,846 MiB GPU MoE cache, and `--moe-cache-cpu-share 0.00`. Prefill is fast because it amortizes weight reads over many tokens; decode reads the weights again per token. The `:8081` 2-slot case doubles expert misses/PCIe copies and splits the cache, producing the 2.76–4.24 per-slot and ~3.6 aggregate rates.
5. **Highest-value local experiments:** `--moe-cache-cpu-share` 0.25 / 0.50 / 1.00; remove `-cmoe`; remove `-ot .ple_.*=CPU`; KV `q4_0` vs `q8_0`; `--split-mode row` vs `layer`; threads 6 / 8 / 12; MTP draft n-max 1 / 3 / off. Exact commands are in [`BENCHMARK_MATRIX.md`](BENCHMARK_MATRIX.md).
6. **Strata Compact is the throughput challenger:** historical `:8082` Strata log (489 requests) has median decode **74.0 tok/s**, median prefill **1,616.2 tok/s**, ~96% expert-cache hit, 58–72% MTP acceptance, 128K context, INT8 KV, a Q4-class compact pack. Q4_K_XL is **5.14 bpw** and 131K but ~21.7 tok/s median. **Do not revert on speed alone.** Run a task-quality A/B. If quality holds and speed is the priority, Strata Compact is the stronger interactive profile; if precision/131K is the priority, keep Q4_K_XL and tune the cache/PLE offload.
7. **Current topology:** Agent Zero v2.16 (commit `2b0b3a4`) is running on `:5080`; Strata is installed (0.2.37 / build 0.1.89) but its runtime is **stopped**; `:8081` is exited; `:8080` is free. Hermes points at the Q4_K_XL path on `:8082`, context 125,000, compression 0.75 / `threshold_tokens` 49,152. The README and `docs/jarvis/phase2/ARCHITECTURE.md` still describe the older Strata / GPU-0-desktop topology; this phase corrects that drift.
8. **No production changes were made.** Every variant is reversible. The next step is an approved maintenance window for the A/B, not an automatic swap.

## Deliverables (the ten from the mission)

| # | Deliverable | Where |
|---|---|---|
| 1 | Current architecture assessment | [`01-current-assessment.md`](01-current-assessment.md) |
| 2 | Performance bottleneck analysis | [`02-bottleneck-and-research.md`](02-bottleneck-and-research.md) §2 |
| 3 | Research findings with source links | [`02-bottleneck-and-research.md`](02-bottleneck-and-research.md) §2–§3.4 and [`02b-research-and-comparison.md`](02b-research-and-comparison.md) §3.5–§3.7 |
| 4 | Comparison of promising alternative technologies | [`02b-research-and-comparison.md`](02b-research-and-comparison.md) §4 |
| 5 | Recommended target architecture | [`03-target-roadmap-acceptance.md`](03-target-roadmap-acceptance.md) §5 |
| 6 | Prioritized optimization roadmap | [`03-target-roadmap-acceptance.md`](03-target-roadmap-acceptance.md) §6 |
| 7 | Exact hardware-specific benchmark configurations | [`BENCHMARK_MATRIX.md`](BENCHMARK_MATRIX.md) + §7 of the roadmap |
| 8 | Safe implementation plan with backups and rollback | [`03-target-roadmap-acceptance.md`](03-target-roadmap-acceptance.md) §8 + [`BENCHMARK_MATRIX.md`](BENCHMARK_MATRIX.md) §8 |
| 9 | Acceptance criteria for every phase | [`03-target-roadmap-acceptance.md`](03-target-roadmap-acceptance.md) §9 |
| 10 | Verified vs hypothesis vs untested | [`03-target-roadmap-acceptance.md`](03-target-roadmap-acceptance.md) §10 |

## Reading order

- **Decision first:** this README, then [`01-current-assessment.md`](01-current-assessment.md) §1.3 (documentation drift) and §1.4 (what is actually running).
- **Why the numbers are what they are:** [`02-bottleneck-and-research.md`](02-bottleneck-and-research.md) §2 (measured baseline) and §2.2 (why prefill is fast / decode slow).
- **What to try, exactly:** [`BENCHMARK_MATRIX.md`](BENCHMARK_MATRIX.md) §2–§7 (flags, matrix, harness rules, task suite, metrics).
- **How to change safely:** [`03-target-roadmap-acceptance.md`](03-target-roadmap-acceptance.md) §8 (snapshot, maintenance window, canary, rollback) and §9 (acceptance).
- **What is proven vs speculative:** §10 of the roadmap. Treat every row in “Hypotheses” as untested until the A/B produces a paired result.

## Evidence policy

- **Verified on this host:** measured from the live `:8082` container log, `/v1/models`, `podman inspect`, `nvidia-smi`, `free`, or the GGUF metadata. Exact commands and outputs are recorded in the docs.
- **Historical:** the Strata `:8082` and `:8081` figures come from 2026-12-27 logs/Phase 3 records. The Strata runtime is stopped and the `:8081` container is exited; those numbers are retained as a comparison baseline, not as current live measurements.
- **Public/vendor/community:** labelled as such and not claimed as this host's results. The Qwen4 architecture/quant-size facts come from model cards and the Ollama tag; the llama.cpp MoE-cache behavior comes from the 1.2.0 docs/manpages and PRs.
- **Hypothesis:** plausible but not measured on this host with the exact variant.
- **Untested:** no data.
- Public numbers are never substituted for local measurements. A negative result is a finding: keep the incumbent and document why.

## Non-negotiables carried forward

- 4-bit minimum average weight precision. The current Q4_K_XL averages **5.14 bpw** (36.228 GB × 8 / 56.3767B params). The IQ4_XS 8081 path is a 4.25 bpw-class audit per Phase 3. The Strata compact pack is Q4-class; its exact weighted average was not re-audited in this phase.
- No silent context downgrade. The Q4_K_XL target is 131,072; Strata Compact is 128,072/131,072 depending on the profile/runtime. Any 64K comparison is explicitly labelled and never the production default.
- No production changes during research. No Docker over Podman. No GPU pooling. No cloud LLM. No replacement of a working component without a task-quality A/B. No claim without verification. All experiments reversible.
- Preserve the Git workflow: validate, review, scan, commit, push, verify remote state, update `GIT_STATUS.md`.

## What is deliberately not claimed

- That `--moe-cache-cpu-share` or removing `-cmoe` will improve this host. The engine log says the CPU share “may be faster”; that is a hypothesis, not a result.
- That Strata Compact is better on task quality. Its throughput advantage is historical; quality was not re-run head-to-head here.
- That QEngine, Betelgeuse, or RustingStrata would be faster on this exact host. They have no exact-host data in this phase.
- That the 16K 18.41 tok/s decode figure represents steady-state speed. It is a 31-token output; the 50K/11K tasks with 4,000–9,000-token outputs are the better decode evidence (19–26 tok/s).
- That the 8081 2-slot numbers are interactive. They are not; they are a two-request offload stress test.

## Completion gates (A/B/C)

Phase 5 completes research/documentation, not the full mission. The next implementation work is governed by:

| Gate | Required outcome | Status |
|---|---|---|
| A. Production reliability | Resolve fallback, compression threshold, boot persistence, and recovery behavior | Open |
| B. Jarvis implementation | Install/test specialist profiles, skills, delegation, memory, task execution, Agent Zero, computer use, and voice | Open |
| C. Publication and soak | Acceptance tests, docs, rollback drill, 24–72 h soak, and verified GitHub publication | Open |

The experimental A/B tuning belongs in an approved maintenance window. It must not be mixed into ordinary production operation or silently change the live model. Gate A must pass before Gate B claims a reliable Jarvis; Gate C only after a measured soak and a verified remote commit. Phase 5 does not complete A/B/C.

## Immediate next actions

1. Reconcile the README/architecture docs to the live Q4_K_XL topology (this phase).
2. Snapshot the container image digest, cmdline, env, `/v1/models`, GPU/RAM state, and logs; record SHA-256.
3. Schedule an approved maintenance window. Stop `:8082` only for the A/B; keep the old container intact and startable.
4. Run the exact one-variable matrix in [`BENCHMARK_MATRIX.md`](BENCHMARK_MATRIX.md) §2–§7, starting with `--moe-cache-cpu-share` and the `-cmoe`/PLE-offload variants.
5. Run the 10-task suite and the 16K/32K/64K/96K/128K ladder on the winner; do not promote on tok/s alone.
6. If Strata Compact wins on task success at acceptable latency, switch the interactive profile with a backup/rollback; otherwise keep Q4_K_XL and document the negative result.
7. Update `GIT_STATUS.md`, commit, push, verify `origin/main`, and report the hashes.