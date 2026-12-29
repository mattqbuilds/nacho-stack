# 1. Current Architecture Assessment

**Scope:** read-only audit of the live host as of 2026-12-28 22:15 MST. No service was stopped, restarted, reconfigured, or benchmarked with inference traffic. The only actions were read-only queries: `podman inspect`, `podman logs`, `/v1/models`, `nvidia-smi`, `free`, `strata runtime status`, and `hermes config get`.

**Evidence policy:** “Live” means observed on this host during this phase. “Historical” means the 2026-12-27 Strata/`:8081` records in `docs/jarvis/phase3/OPTIMIZATION_MISSION_REPORT.md` and `GIT_STATUS.md`. “Public” means model cards/engine docs/community reports, not this host.

## 1.1 Live topology (actual)

| Surface | State | Engine / image | Model / quant | Context | GPU / RAM | Notes |
|---|---|---|---|---|---|---|
| `:8082/v1` | **Up** (container `q4xl-8082`, up 21 h) | `ghcr.io/ggml-org/llama.cpp:server-cuda`, digest `61cbaa7ba137bc404c6eee1bead5a0969c3fcaa5abdc05889d49ab846e99d581`, build `1.2.0-dev` (commit `6a72ead81`) | `/models/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf` + shard 2; 56,376,690,560 params; 36,228,357,632 bytes; `Q4_K - Medium` | 131,072 (`n_ctx`); `n_ctx_train` 1,048,576 | GPU0 3060 Ti 8 GB + GPU1 3060 12 GB; 21,240 MiB pinned CPU expert/PLE weights; 5,846 MiB MoE cache; ~13.9 GB GPU weights | Single slot (`--parallel 1`); `-cmoe`; `-ot .ple_.*=CPU`; `--moe-cache-fit`; `--split-mode layer`; `-fa on`; `-ctk/-ctv q8_0`; MTP draft n-max 2; 12 threads; `--cache-reuse 256` (log says disabled for this context) |
| `:8081/v1` | **Exited** 37 h ago | same image digest | `Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf`; 2 shards; ~32 GB; 4.25 bpw-class | 65,536 | GPU0 3060 Ti + GPU1 3060; 2 slots (`--parallel 2`) | Historical 2-slot CPU-offload bench; not serving |
| `:8080/v1` | **Free** (no listener) | — | — | — | — | Strata/Gemma fallback port; Strata runtime stopped; Gemma unit not running |
| `:5080/` | Up (Agent Zero container) | `agent0ai/agent-zero:latest`, verified v2.16 / commit `2b0b3a4` (2026-11-17) | Agent Zero's own model preset → `:8082` | — | Container CPU/RAM; no second model resident | Loopback-only `127.0.0.1:5080`; workspace bind mount; not quadlet, so no boot auto-start |
| `:8742/` | Up (Hermes gateway) | Hermes Agent **v1.1.1** (`2026.9.24`, local `4f19896848cf`) | Primary: the Q4_K_XL GGUF path on `:8082` | 125,000 | — | Compression enabled; `threshold 0.75`, `threshold_tokens 49,152`, `target_ratio 0.20`, `protect_last_n 20`, `min_tail_user_messages 3`, `max_attempts 3`, `checkpoint_required false`, `prepare_ahead true` |
| `:445/` | Samba (preserved) | Samba | — | — | — | LAN share; untouched |
| Strata runtime | Installed `0.2.37` (build `0.1.89`, Python 3.12.15) | `strata-q4-lite` | `qwen4-35b-a3b-compact` pack + PLE Q4 + MTP | Profile JSON 65,536; live runtime historically 131,072 / spec 3 / 13,056 MiB | GPU1 historically; 6,293-slot / 6.97 GiB expert cache; 5 pool workers + host | **Runtime stopped**; not the live backend |

**Ports:** `:8082` is mapped by Podman as `127.0.0.1:8082->8082/tcp` (loopback-only on the host, even though the server binds `0.0.0.0` inside the container). `:8081` is stopped. `:8080` is free. `:5080` and `:8742` are loopback/listener-only as shown by `ss`. Firewalld is running; Samba `:445` remains the LAN service.

**GPUs:** GPU0 is the RTX 3060 Ti 8 GB (desktop/compositor plus the Q4_K_XL split); GPU1 is the RTX 3060 12 GB (primary split plus KV/compute). The current Q4_K_XL process uses **both** cards, not just GPU1. That corrects the README/Phase 2 statement that the Ti is desktop-only. The Ti still drives three displays; the model layers are co-located with the desktop, which is why the Ti is not a free second inference card.

**CPU/RAM:** Ryzen 5 5600X (12 logical / 6 physical), 64 GiB DDR4-3200, single socket (no NUMA asymmetry). Live `free` showed ~43 GiB used, ~38 GiB buff/cache, ~19 GiB available, 15 GiB swap (4 GiB used). The Q4_K_XL process has ~23.9 GB RSS and 21,240 MiB of host expert/PLE weights in pinned memory. The container sees 12 CPUs and ~50.7 GiB available at startup.

**Disk:** `/models` is a read-only bind mount from `/var/srv/data/ai/models/qwen4-ud-q4-k-xl/UD-Q4_K_XL` (shard 1 24,719,106,144 bytes; shard 2 11,520,258,240 bytes; total 36,239,364,384 bytes, slightly above the reported 36,228,357,632 due to metadata/shard overhead). The host filesystem has ~51 GiB free on `/models` and ~637 GiB on the overlay. Model assets are not modified by this phase.

## 1.2 What `:8082` actually is

The live `:8082` is **not** a Strata runtime. It is a Podman container named `q4xl-8082`, created `2026-12-28 00:51:00 MST`, running the official `llama.cpp:server-cuda` image with this exact command line:

```
/app/llama-server -m /models/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf \
  --host 0.0.0.0 --port 8082 --jinja \
  -ngl 99 -cmoe -ot .ple_.*=CPU --moe-cache-fit \
  --split-mode layer --ctx-size 131072 --parallel 1 --kv-unified \
  -fa on -ctk q8_0 -ctv q8_0 \
  --spec-type draft-mtp --spec-draft-n-max 2 \
  --cache-reuse 256 --threads 12 --no-webui
```

Key details from the engine log at startup:

- `common_moe_cache_fit: MoE cache arguments, 21240 MiB of weights in the CPU`
- `experts in the CPU: kept as given`
- `--ubatch-size: 2048` (2,745 MiB compute buffers; the cache keeps 1,107 MiB of experts in them during generation)
- `--load-mode: none` (21,240 MiB of host weights in pinned memory; 50,695 MiB RAM available)
- `--moe-cache-cpu-share: 0.00` (not measured on this machine)
- `--threads: 12, batch 12` (not changed)
- `--moe-cache-mib: 5846` (what the two devices have free after the model, context, compute buffers, and margins)
- `the cache holds 33% of the weights in the CPU: --moe-cache-cpu-share may be faster on this machine, scripts/moe-cache-tune.py measures it`
- `cache_reuse is not supported by this context, it will be disabled`

The log's model-load line says `n_slots = 1, n_ctx_slot = 131072, kv_unified = 'true'`; `server_run_i: model loaded`; `listening on http://0.0.0.0:8082`. The `/v1/models` entry reports the GGUF path, 56,376,690,560 params, 36,228,357,632 bytes, `Q4_K - Medium`, `n_vocab` 248,320, `n_embd` 2048, `n_ctx` 131,072, `n_ctx_train` 1,048,576.

**What this means:** the current primary is a high-precision, 131K, two-GPU, CPU-heavy MoE/PLE configuration. It is not the Strata pack, and it is not the 65K two-slot IQ4_XS bench. The mission's premise that Strata is the live backend and that the Ti is desktop-only is stale. The live state is the opposite: Strata is installed but stopped; the Ti is co-allocated with the primary; the Q4_K_XL is the primary.

### Model architecture and precision

Public model-card facts for Qwen4-35B-A3B (confirmed by the Ollama tag, the SolsticeAI/Zhengbingquant cards, and the agentspulse tutorial):

- 35B core MoE, **3B active per token**, 256 experts total (8 routed + 1 shared per layer), 40 layers, 2 KV heads, hidden 2048.
- ~20.5B per-layer n-gram embedding/PLE (“engram”) parameters; ~2B MTP head; ~57B stored on disk.
- Native 1,048,576-token context; hybrid Gated DeltaNet + Qwen Sparse Attention; vision projector; tool calling; thinking.
- The Unsloth `UD-Q4_K_XL` file is described as 24.7 GB core + 11.5 GB IQ4_NL engram + 0.9 GB mmproj (37 GB total). The two local shards are 24.719 GB and 11.520 GB, matching core + IQ4_NL engram; the GGUF does not include the separate mmproj.

Precision check from the live `/v1/models` metadata:

```
36,228,357,632 bytes × 8 / 56,376,690,560 params = 5.14 bits per weight (average)
```

That is above the 4-bit floor. It is an average across all tensors, including embeddings/norms; it is not a per-tensor guarantee. The file name says `Q4_K - Medium`, but the presence of F16/BF16/F32 tensors (gate/norm/PLE components) raises the average. The mission's “do not sacrifice 4-bit average” is satisfied with headroom; no quantization change is needed for compliance.

The GGUF has 911 tensors and 70 metadata keys. The two shards are 24,719,106,144 and 11,520,258,240 bytes. The PLE/engram is the 11.52 GB shard; the core is the 24.72 GB shard. The current config offloads `.ple_.*` to CPU (`-ot .ple_.*=CPU`) and sets `-cmoe` (all MoE weights in CPU), so the 21,240 MiB CPU figure is the core expert + PLE working set that the MoE cache cannot hold. The exact per-tensor split was not parsed in this phase; the engine log's 21,240 MiB is the authoritative working-set number.

## 1.3 Documentation and configuration drift (important)

| Item | Live / current | Older docs/profile | Impact |
|---|---|---|---|
| Primary engine | Raw `llama.cpp` Q4_K_XL container `q4xl-8082` | README/Phase 2 say Strata `:8082`, `qwen4-35b-a3b-compact` | The mission's “Strata backend” premise is stale. The report must benchmark/plan against the live Q4_K_XL and keep Strata as the alternative, not the incumbent. |
| Primary context | 131,072 | README/Phase 2 say 131,072 (good) but profile JSON says 65,536 | The live container is 131,072; the Strata JSON is stale. Do not silently lower to 64K. |
| Primary model precision | Q4_K_XL, 5.14 bpw average, 56.37B stored | README says “Unsloth Dynamic UD Q4_K_XL” (correct) but calls it Strata compact | The compact pack is a different artifact; do not equate the Q4_K_XL file with the Strata pack. |
| GPU assignment | Both GPUs split for Q4_K_XL; Ti 4.6 GB + 3060 9.3 GB | README/Phase 2 say GPU1 primary, Ti desktop-only | The Ti is part of inference. Desktop still runs on it. Do not claim a free second card. |
| `:8081` | Exited 37 h ago | Phase 3 describes it as the OpenJarvis/llama.cpp 2-slot bench | It is not serving. The 2.76–4.24 figures are historical bench numbers. |
| `:8080` / Strata | Free / runtime stopped | README/Phase 2 say Strata primary on `:8080` or `:8082` | Strata is installed but not live. The 74 tok/s Strata figure is historical. |
| Agent Zero | v2.16 running on `:5080` | Phase 2 says v2.16 / commit `2b0b3a4`; Phase 1 said unverified | Current: v2.16, not quadlet, no boot auto-start. |
| Hermes model | Q4_K_XL GGUF path, `:8082`, context 125,000 | Phase 3 says `qwen4-35b-a3b-compact`, 125,000 | Hermes is already pointed at the Q4_K_XL path. The model ID is the file path, not the Strata pack name. |
| Hermes compression | 0.75 / `threshold_tokens` 49,152 / target 0.20 / protect 20 / min tail 3 / max attempts 3 / checkpoint_required false / prepare_ahead true | Phase 3 says 0.75 / 93,750; older docs say 0.50 / 55,705 | The live `threshold_tokens` is 49,152 (0.75 × 65,536), which conflicts with the 125,000 context. This is a config inconsistency to test, not a silent change. |
| Hermes fallback | `fallback_providers: []`; `llama-gemma.service` inactive | README/Phase 3 say Gemma 4 12B is the sole fallback | No current automatic fallback. If redundancy is required, restore/configure Gemma or another fallback in an approved maintenance window; do not claim an active fallback. |
| Toolsets/skills | 18 CLI toolsets; skills present (knowledge-management, computer-operator, jarvis-task-execution, linux-systems-engineering, etc.) | Phase 4 maps four proposed specialist skills; Phase 1 counted 1,048, Phase 2 counted 1,042 | Counting-method difference; not reconciled. Do not claim a single skill count. |
| Delegation | Default mode (fail-closed); `profile_routes` proposed/not applied | Phase 4 proposes specialist profiles | No production delegation change. |
| Boot persistence | `strata-jarvis.service` disabled/inactive; Agent Zero not quadlet; `podman-restart.service` disabled | Phase 1/2 flag these gaps | Reboot would not auto-start Strata or Agent Zero; the current Q4_K_XL container would also need a restart policy/quadlet. |

**Why the drift matters:** the mission asks for an assessment of the existing system. The existing system is the Q4_K_XL container, not the Strata profile. A report that benchmarks Strata would be measuring a stopped service; a report that benchmarks the 8081 two-slot lane would be measuring a exited stress test. This phase anchors to the live `:8082` Q4_K_XL and keeps Strata/`:8081` as explicit alternatives with historical labels.

## 1.4 Hermes and Agent Zero responsibilities

**Hermes v1.1.1** is the primary orchestrator and gateway (`:8742`). Live config:

- Model: `/models/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf` (the file path, not a Strata pack name).
- Base URL: `http://127.0.0.1:8082/v1`; API key set (redacted in this report).
- Context: 125,000; max tokens 131,072 in the Phase 3 record; the live `model.context_length` is 125,000.
- Reasoning/temperature/top_p/top_k: the Phase 3 record says high reasoning, temp 0.6, top_p 0.95, top_k 20, vision CPU. Verify with `hermes config get` before changing; this phase did not modify Hermes.
- Compression: enabled; `threshold 0.75`, `threshold_tokens 49,152`, `target_ratio 0.20`, `tail_mode lean`, `protect_last_n 20`, `min_tail_user_messages 3`, `max_attempts 3`, `checkpoint_required false`, `prepare_ahead true`, `in_place true`, `protect_first_n 3`, `abort_on_summary_failure false`.
- Toolsets: 18 CLI toolsets (browser, clarify, code_execution, computer_use, connections, cronjob, delegation, file, image_gen, memory, mobile_device, session_search, skills, terminal, todo, tts, vision, web). The actual per-request schema cost depends on enabled tools/platform rendering; this phase did not measure token savings from trimming.
- Skills: installed skill library including knowledge-management, computer-operator, jarvis-task-execution, linux-systems-engineering, and the Phase 4 proposed packs. The Phase 4 four packs were installed by 2026-12-28 (acceptance evidence lists them).
- Delegation: current mode Default (fail-closed); `profile_routes` is proposed, not applied. Advanced Delegation v1.3.0 is installed and compatible with Hermes 1.1.1 (`requires_hermes >=0.22.5`), but the production config does not use `profile_routes`.

**Agent Zero v2.16** (`2b0b3a4`, 2026-11-17) is a separate rootless Podman container on `:5080`, with a persistent `/a0/usr` workspace and its own browser/terminal/file tools. It is not quadlet and has no boot unit; `podman-restart.service` is disabled, so it will not auto-start after a reboot. It calls the same `:8082` Q4_K_XL through its model preset. The verified Phase 2 delegation path was:

```
/var/home/nacho/.local/bin/a0 --host http://127.0.0.1:5080 headless \
  --new-chat --output jsonl --print "<task>"
```

Host access (F3/F4) and computer use were off after the controlled tests. The division of responsibility should be:

- **Hermes:** planner/router/verifier, memory, skills, scheduling, user-facing turn, final verification. It should not run a second full agent loop on the same prompt.
- **Agent Zero:** isolated executor for browser/terminal/file/multi-step sandbox work. Send a task packet with constraints, output contract, and verifier; accept structured results; do not duplicate planning or tool schemas.
- **Inference:** one primary at a time on `:8082`. Agent Zero is a client, not a second model resident. If a future lane needs a separate model, use an isolated port/process and a justified reason, never a competing primary.

This division avoids duplicate model calls and duplicate tool execution. It also means Agent Zero's boot persistence is a separate gap: add a quadlet/version pin/memory cap if it must survive reboot, but do not change it while Hermes is using it without an approved window.

**Fallback status (important):** `hermes config get fallback_providers` returns `[]`, and `llama-gemma.service` is inactive. The README/Phase 3 claim that Gemma 4 12B is the sole fallback is historical. There is currently **no configured automatic fallback** for `:8082`; if the primary fails, Hermes has no provider fallback and the execution lane also depends on `:8082`. Restore/configure a fallback (Gemma or another approved local model) only in an approved maintenance window, with the same exclusive-VRAM/failover discipline, and verify `/v1/models` + a real completion + one tool task. Do not present the historical failover test as current capability.

## 1.5 Strata status and the historical baseline

Strata `0.2.37` (build `0.1.89`, Python 3.12.15) is installed. The profile `launch-jarvis-primary` is present, but `strata runtime status --profile launch-jarvis-primary --json` returns `{"ok": true, "profile": "launch-jarvis-primary", "state": "stopped"}`. The launch JSON for `:8082` points at the compact pack, PLE Q4, expert profile, `--kv int8`, `--prefill 4096`, `--spec 2`, `--max-context 65536`, `--conversation-cache-mib 13056`, and the MTP runtime path. The Phase 3/GIT_STATUS records say the live runtime historically used `--spec 3`, 131,072, and 13,056 MiB; the JSON is stale. The runtime is stopped now, so neither is current.

The historical Strata `:8082` record (Phase 3, 2026-12-27) is the throughput challenger:

- 489 parsed requests; decode median 74.0 tok/s (min 23.9, mean 74.66, max 135.4); prefill median 1,616.2 tok/s (mean 1,417.2, max 2,483.5; the 9.0 minimum is a cold/error case).
- Expert cache 6,293 slots / 6.97 GiB; ~96% hit; MTP acceptance 58–72%; 128K context; INT8 KV; `--prefill 4096`; 5 pool workers + host; `pcie_frac 0.00` live (default 0.55); 13,056 MiB conversation cache.
- The historical `:8081` IQ4_XS bench is the 2.76–4.24 source: 2 slots, 2 × 20,017 prompt, 256 output, prefill 417.9/415.6, decode 2.76/4.24, TTFT 47.90/48.22 s, wall 142.037 s, aggregate ~3.6 tok/s.

These are **historical**, not current. They are useful for the comparison because they show what the compact/Q4-class path can do when the engine is Strata and the lane is single-slot. They are not a claim that Strata is currently running or that Q4_K_XL is slower because of the model alone; engine, packing, expert placement, and concurrency differ.

## 1.6 Resource budget and boot/persistence

**Q4_K_XL `:8082` (live):**

| Component | Estimate |
|---|---|
| GPU weights/compute (both cards) | ~13.9 GB (9.3 GB on 3060 + 4.6 GB on Ti) |
| Host pinned expert/PLE weights | 21,240 MiB (~20.7 GiB) |
| GPU MoE cache | 5,846 MiB (~5.7 GiB) |
| KV/compute/scratch | within the 131K cap; elastic, actual slot usage lower |
| Process RSS | ~23.9 GB (includes pinned/mapped weights and CUDA/host buffers) |
| Host available at startup | ~50.7 GiB in the container; host ~19 GiB available with other workloads |

The 21,240 MiB CPU figure plus 13.9 GB GPU plus cache/KV is close to the 36.2 GB model size; the rest is KV/scratch and runtime overhead. The CPU is the dominant working set. This is why the MoE cache CPU share and the `-cmoe`/PLE offload are the first A/B axes, not KV quantization or thread count.

**Strata Compact (historical):** ~20 GiB pinned/expert working set + 13.0 GiB conversation cache + ~1.5 GiB KV/streaming + OS/desktop 8–12 GiB. Running it concurrently with Q4_K_XL is not possible on this host; the 12 GB card and 64 GB RAM do not have two 36 GB-class working sets. Use a maintenance window / exclusive switch, not simultaneous serving.

**Boot/persistence:**

- `strata-jarvis.service` is disabled + inactive; the Strata runtime is manual. Reboot would not auto-start it.
- `q4xl-8082` is a Podman container; check whether it has a restart policy/quadlet. The current container was started manually and has been up 21 h. If it has no restart policy, a reboot would leave `:8082` down. This is a gap to fix with a quadlet/systemd unit and a health check, approved separately.
- Agent Zero is not quadlet; `podman-restart.service` is disabled. It will not auto-start after reboot.
- Hermes gateway and Samba are separate services; they were not changed.

**Implication:** the current “production” is a manually started container plus manually started Agent Zero/Strata. A boot-persistence plan should cover all three, with a single `jarvis-up.sh`/quadlet and a health check, but not in this research phase.

## 1.7 What this phase verified vs did not verify

**Verified live (this phase):**

- `:8082` container/image/cmdline, model metadata, 131K context, 1 slot, GPU split, CPU expert/PLE working set, MoE cache size, CPU share 0.00, `--cache-reuse` disabled, 12 threads, q8_0 KV, FA on, MTP n-max 2.
- The 240-task/231-completed/185-long log parse and the metric medians/p90s in §2.
- The 16K/9.3K historical records and the 50K/11K task rows from the current log.
- Strata runtime state `stopped`; `:8081` exited; `:8080` free; Agent Zero v2.16 on `:5080`; Hermes v1.1.1 and its config values; port binds/firewalld state.
- The Q4_K_XL size/params/5.14 bpw average from `/v1/models` and the shard sizes.

**Not verified in this phase:**

- Any A/B of the proposed flags (`--moe-cache-cpu-share`, `-cmoe` removal, PLE offload removal, KV q4_0, split mode, threads, MTP n-max).
- Head-to-head Strata Compact vs Q4_K_XL task quality/agentic success.
- The 32K/64K/96K/128K ladder on the current Q4_K_XL (16K is a historical derived PASS; 32K was blocked by an external task; 64K+ not started).
- Compression correctness, tool-call accuracy, multi-step completion, recovery after interruption, long-session stability, or 24–72 h soak.
- Any exact-host result for QEngine/Betelgeuse/RustingStrata, or 2×12 GB QEngine with GPU0 reassignment.
- End-to-end voice/STT/VAD or continuous screen understanding.

Those are the acceptance gates in §9; none should be assumed from the historical records or public benchmarks.