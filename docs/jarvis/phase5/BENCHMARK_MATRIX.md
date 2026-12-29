# Phase 5 Benchmark Matrix and Safe Execution Runbook

**Companion to:** [`03-target-roadmap-acceptance.md`](03-target-roadmap-acceptance.md) and [`02-bottleneck-and-research.md`](02-bottleneck-and-research.md)
**Host:** Bazzite / Fedora Atomic, Ryzen 5 5600X (12 logical / 6 physical), 64 GiB DDR4-3200, RTX 3060 12 GB (GPU1), RTX 3060 Ti 8 GB (GPU0), rootless Podman, Hermes v1.1.1, llama.cpp 1.2.0-dev Q4_K_XL on `:8082`, Strata 0.2.37 installed/stopped, Agent Zero v2.16 on `:5080`.
**Status:** plan only. **No production changes were made.** Every variant requires an approved maintenance window and a verified rollback. The live `:8082` is a single-slot Q4_K_XL; the `:8081` container is exited; Strata is stopped.

## 1. Rules of engagement

1. **Production is read-only during research.** Do not stop/start/restart/reconfigure `:8082`, `:8080`, `:445`, `:8742`, or DP-3/4 without an explicit approved maintenance window. Do not change Hermes config, model files, quantization, context, GPU assignment, or the container cmdline during research.
2. **One variable per experiment.** Keep the same model/pack/quant/context/temperature/max-tokens/prompts/reps. Change only the axis under test. Record the exact cmdline/image/engine/version and the resolved effective args (`--moe-cache-fit` expansion, etc.).
3. **Cold vs warm.** Force cold with a unique nonce/prefix; never let a cache hit masquerade as throughput. Report warm separately. The current `--cache-reuse 256` is disabled by the engine for this context; LCP-based slot selection/prefix reuse is the effective mechanism.
4. **Reps and decision cells.** 3 reps for screens; 4 reps for decision cells. Use the user's actual workload for decision cases; generic 8k/16k cells are exploratory and never promotion-eligible. A null result is a finding; keep the incumbent and document why.
5. **Do not run `:8081` and `:8082` benchmarks concurrently.** Do not run both LLMs on the 3060. Do not run a second full model on the same GPUs while `:8082` is loaded: the 12 GB card is ~9.3 GB used (~2.7 GB free) and the 8 GB Ti ~4.6 GB used (~3.4 GB free). A full 36.2 GB model will not fit; use a maintenance window or a smaller/CPU proxy.
6. **No 4-bit floor violation.** Every candidate must be tensor-audited; average ≥4 bits/weight. The Q4_K_XL is 5.14; the IQ4_XS path is 4.25-class; the Strata compact pack is Q4-class (re-audit if used). KV quantization is separate from weight precision and needs its own quality/long-context check.
7. **No silent context downgrade.** Keep 131,072 for Q4_K_XL / 128,072–131,072 for Strata. A 64K comparison is labelled and never the production default. Report the largest prompt actually run; full-cap prefill is untested unless approved.
8. **No claim without verification.** A listening port is not a loaded model. Use a real completion with a generous output budget, check the model id/context/VRAM, and match the server task/release. A client timeout/exit 124 is not proof the server stopped.

## 2. Baselines (exact)

### 2.1 Current `:8082` Q4_K_XL (live container `q4xl-8082`)

Image: `ghcr.io/ggml-org/llama.cpp:server-cuda`, digest `61cbaa7ba137bc404c6eee1bead5a0969c3fcaa5abdc05889d49ab846e99d581`, build `1.2.0-dev`, commit `6a72ead81`.

```
/app/llama-server -m /models/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf \
  --host 0.0.0.0 --port 8082 --jinja \
  -ngl 99 -cmoe -ot .ple_.*=CPU --moe-cache-fit \
  --split-mode layer --ctx-size 131072 --parallel 1 --kv-unified \
  -fa on -ctk q8_0 -ctv q8_0 \
  --spec-type draft-mtp --spec-draft-n-max 2 \
  --cache-reuse 256 --threads 12 --no-webui
```

Engine-resolved effective MoE cache (from the log):

```
--moe-cache-mib 5846 --moe-cache-cpu-share 0.00 -lm none -t 12 -tb 12 -ub 2048
```

21,240 MiB of weights in CPU (experts/PLE kept as given); 5,846 MiB GPU cache; `--load-mode none` (pinned host weights); `--cache-reuse` disabled by the engine. The model is 56,376,690,560 params / 36,228,357,632 bytes / 5.14 bpw average; shards 24,719,106,144 + 11,520,258,240 bytes.

**Baseline observed (live log):** 240 tasks / 231 completed / 185 long; decode median 21.68 (p90 34.14) for ≥100 output; prefill median 387.67 (p90 462.93) for prompts ≥1,000; MTP acceptance median 0.75. Historical 16K: 702.00 prefill / 18.41 decode (31 tokens) / 26.606 s wall. Historical 9.3K: 624.10 / 26.50 / 16.55 s. 50K task 241652: 19.1 tok/s / 4,290 output / 0.70981.

### 2.2 Historical `:8081` IQ4_XS two-slot lane (container exited 37 h)

Image digest is the same `61cbaa7b…`; model `/models/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf` + shard 2; ~32 GB; 4.25 bpw-class; 65,536; 2 slots.

```
/app/llama-server -m /models/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf \
  --host 0.0.0.0 --port 8081 --jinja \
  -ngl 99 -cmoe -ot .ple_.*=CPU --moe-cache-fit \
  --ctx-size 65536 --parallel 2 --kv-unified \
  -fa on -ctk q8_0 -ctv q8_0 \
  --spec-type draft-mtp --spec-draft-n-max 2 \
  --cache-reuse 256 --threads 10 --no-webui
```

Baseline (historical): full 20k/slot, 256 output; prefill 417.9/415.6; decode 2.76/4.24; TTFT 47.90/48.22 s; wall 142.037 s; aggregate ~3.6 tok/s. This is the mission's 2.76–4.24 / ~416 source. It is a concurrency/offload stress test, not interactive. Keep `:8081` isolated/stopped; do not benchmark it concurrently with `:8082`.

### 2.3 Historical Strata Compact baseline (runtime stopped)

Launch JSON args (from `~/.local/state/strata/launch/jarvis-qwen4-8082.json`):

```
--pack .../qwen4-35b-a3b/main/compact/pack
--native .../compact/Compact.gguf
--native-dense-gguf .../compact/Compact.gguf
--ple-gguf .../Qwen4-35B-A3B-PLE-Q4.gguf
--expert-profile .../compact/profile.bin
--ple-io direct
--expert-cache auto
--kv-grow
--prefill 4096
--kv int8
--vision
--spec 2
--max-context 65536
--conversation-cache-mib 13056
--mtp .../compact/mtp/rt
```

Historical live runtime correction: `--spec 3`, `--max-context 131072`, `--conversation-cache-mib 13056` (the JSON is stale). Historical metrics: 489 requests, median decode 74.0 / prefill 1,616.2 / 96% expert hit / 58–72% MTP / 6,293 slots / 6.97 GiB / INT8 KV / 5 pool workers + host / `pcie_frac 0.00` live (default 0.55) / Q4-class compact pack.

**Strata tuning flags:** the launch JSON gives the exact baseline args. For A/B axes (spec 2/3/4, pool workers 4/5/6, `pcie-frac` 0.25/0.55/1.0, prefill 2048/4096/8192, KV int8 vs k8v4, context 64K vs 128K), confirm exact flag names with `strata --help` / `strata launch --plan` before use; the Phase 3 report lists the intended axes but does not guarantee every flag spelling. Do not guess a flag that aborts the launch.

## 3. A/B matrix (one variable at a time)

### 3.1 Q4_K_XL `:8082` axes

| # | Axis | Baseline | Variants | Why / expected mechanism | Decision cell |
|---|---|---|---|---|---|
| 1 | MoE cache CPU share | 0.00 (resolved) | 0.25 / 0.50 / 1.00 | CPU computes a share of cache misses while the GPU handles hits/uploads; log says it may be faster | 1k/8k prompts, 256–1024 output, 3 reps |
| 2 | `-cmoe` | set (all MoE CPU) | remove / keep | Tests whether the engine's MoE cache path wants MoE on GPU with CPU fallback; may change VRAM/PCIe | 1k/8k, 256–1024 output |
| 3 | PLE offload | `-ot .ple_.*=CPU` | remove / keep | Tests the 11.52 GB IQ4_NL engram placement; may free CPU/VRAM or hurt | 1k/8k, 256–1024 output |
| 4 | KV quant | `-ctk/-ctv q8_0` | q4_0 / k8v4 if supported | Frees VRAM for cache/experts; quality/long-context risk | 1k/8k throughput + 32K/64K QA |
| 5 | Split mode | `layer` | `row` / asymmetric override | PCIe/layer balance across 12 GB + 8 GB | 1k/8k, 32K |
| 6 | Threads | 12 (`-t/-tb`) | 6 / 8 / 12 | CPU expert compute; 12 logical / 6 physical | 1k/8k prefill/decode + CPU use |
| 7 | MTP n-max | 2 | 1 / 3 / off | Net acceptance/verification tradeoff | 1k/8k, 256–1024 output |
| 8 | Ubatch | 2048 | 1024 / 4096 | Prefill/TTFT/memory; decode mostly unchanged | 8k/32k prefill/TTFT |
| 9 | Slots | 1 | 2 (aggregate only) | Multi-agent aggregate; not interactive | Separate aggregate test, not decision |
| 10 | `--cache-reuse` | disabled by engine | remove / keep (no-op expected) | Clean the cmdline; do not count as a knob | 1k/8k cold/warm |

**Order:** start with axis 1 (the log's explicit “may be faster”), then axis 2/3 (the 21,240 MiB CPU working set), then KV/split/threads/MTP/ubatch. Do not change two axes at once. If a variant OOMs or fails to load, record the exact error/VRAM/RAM and keep the baseline; do not retry with a different variable in the same cell.

### 3.2 Strata Compact axes (if the runtime is started for the A/B)

| Axis | Baseline | Variants | Why |
|---|---|---|---|
| Spec / MTP | 3 (live correction; JSON says 2) | 2 / 3 / 4 / off | Live is 3; profile/JSON says 2; measure acceptance/TTFT/decode |
| Pool workers | 5 (default) | 4 / 5 / 6 | CPU expert pool; don't saturate 12 logical |
| `pcie-frac` | 0.00 live (default 0.55) | 0.25 / 0.55 / 1.0 | PCIe 26.3 GB/s vs DDR4; balance PCIe vs CPU expert compute |
| Prefill chunk | 4096 | 2048 / 8192 | Prefill/TTFT vs memory/cache |
| KV | int8 | k8v4 if supported | Free VRAM for experts if pressure is real; quality check |
| Context | 131072 (live correction) | 65536 / 131072 | Latency/memory vs deep-work; 64K is labelled, not a silent downgrade |
| Slots | 1 | 2 (aggregate only) | Single-user latency vs aggregate; 2-slot is not the interactive target |

Use the exact launch JSON/runtime cmdline for the baseline; do not edit a stale JSON and expect the running engine to use it. `strata runtime status --profile ... --json` and the process cmdline are authoritative.

### 3.3 Decision rule

Use 4 reps for decision cells when the choice matters; 2 is a screen, not a decision. Separate decision cases (actual user workload) from exploratory cells (generic 8k/16k). Compare paired per-rep deltas, not medians alone. Require every decision case to pass:

- median paired decode gain ≥5%;
- at least 3/4 reps positive (>0.5 tok/s);
- no TTFT regression >5% (allow a >0.10 s absolute escape hatch only for ~0 s TTFT reps);
- no total regression >2%;
- lower per-rep decode CV than the incumbent;
- no task-quality/tool/compression regression.

A few positive reps or a mixed/tie-heavy sign split is noise: stop that axis and investigate the mechanism. A total-time win with a TTFT regression is not a pass. Require per-row TTFT, decode tok/s, and draft accept/reject counts—not just total time. If no axis clears, keep the baseline and record the negative result.

## 4. Harness rules and minimal sketch

**Rules:**

- Use `/tokenize` to size prompts; reject outside tolerance (e.g., ±256 tokens). Force cold with a unique nonce at the start; a suffix nonce or cache hit is not valid prefill.
- Use `max_tokens` 256 for throughput, 1024 for quality; temperature 0; fixed prompt sizes (1k/8k/32k/64k/128k); both short and long document QA.
- Parse server timings (`timings`/`prompt_eval_time`/`eval_time`/usage), not log watermarks. Check the response model id/context and `truncated=0`/task release. Match the request to the server task by total tokens/time, not log line offset.
- Sample VRAM/RAM/peak before/during/after; record available RAM, not just free. Record GPU clocks/power/temp if available.
- Do not send inference while the slot is busy. If busy, wait or refuse; do not kill/restart a healthy runtime to clear a stuck task. Establish task state first.
- Run each config sequentially on the intended GPU. Start isolated, wait for generation readiness (not just a listening port), run the matrix, stop the process group, verify port/VRAM free before the next. Restore production and verify checksums/model mtimes after.
- Record the exact payload (prompt hash/nonce, tokens, max_tokens, temperature, model id), server task id, timings, VRAM/RAM, and the exact cmdline/image/engine/version.

**Minimal sketch (adapt, do not blindly run):**

```python
import json, time, urllib.request

def ask(base, model, prompt, max_tokens=256, temperature=0, timeout=1200):
    payload = {
        "model": model,
        "prompt": prompt,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }
    t0 = time.time()
    req = urllib.request.Request(
        base + "/v1/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    wall = time.time() - t0
    t = d.get("timings", {}) or {}
    return {
        "wall_s": round(wall, 3),
        "prompt_n": t.get("prompt_n"),
        "prompt_ms": t.get("prompt_ms"),
        "prefill_tps": t.get("prompt_per_second"),
        "predicted_n": t.get("predicted_n"),
        "predicted_ms": t.get("predicted_ms"),
        "decode_tps": t.get("predicted_per_second"),
        "draft_n": t.get("draft_n"),
        "draft_accepted": t.get("draft_n_accepted"),
        "usage": d.get("usage"),
        "content": d.get("choices", [{}])[0].get("text", "")[:200],
    }
```

For chat completions, use `/v1/chat/completions` and the equivalent timings; for Strata, use its OpenAI-compatible timing fields and engine log lines. The existing `:8081` harness pattern (`/tokenize`, `/v1/completions`, server `timings`, VRAM sampler, explicit PID waits, unique nonces) is the template; adapt it for `:8082`/Strata with the same discipline. Do not run the harness while a user task is active; the slot is single.

## 5. Task suite (synthetic vs agentic)

Synthetic throughput: prefill/decode at context depths, TTFT, VRAM/RAM, MTP acceptance. Agentic tasks each need a deterministic verifier; model self-report is not success.

1. **Code repair:** failing test → patch → tests pass; count tool calls/tokens/time.
2. **Repo search:** answer a question requiring 3+ files/rg; verifier checks citations/answer.
3. **File edit:** apply a patch, run formatter/linter/tests, diff review.
4. **Terminal operation:** create/run/clean a sandbox task; verify exit state; no destructive actions.
5. **Browser:** fill/form or extract from a local page; verifier checks DOM/result.
6. **Long-document QA:** 32K/64K/128K context; verifier checks key facts and citations.
7. **Memory recall:** retrieve a fact from Obsidian/task journal after compression; verifier checks the fact.
8. **Compression correctness:** force compression; verify key facts, tool pairing, no lost user turns, no orphaned tool calls, summary not grow.
9. **Interrupted-task recovery:** kill mid-task; resume; verify idempotent completion.
10. **Multi-step delegation:** Hermes → Agent Zero executor → verification; verify no duplicate model calls and a structured result.

**Targets (not results):** tool-call accuracy ≥95%; multi-step completion ≥90%; compression key-fact recall ≥95%; no lost user/tool turns; recovery 100% in drills; coding tasks pass their verifiers; long-session stability no leaks/crashes. Adjust only with a written baseline, never to accept a regression. A 4-rep decision cell with 3/4 positive and the §3.3 gates is the minimum for a promotion claim.

## 6. Metrics and reporting

| Metric | Definition | Report |
|---|---|---|
| TTFT | Request send → first output token (include prompt processing; cold/warm; reasoning separately if applicable) | p50/p95, per cell |
| Prefill tok/s | Prompt tokens / prompt-eval time (per slot; aggregate for multi-slot) | p50/p95, cold/warm |
| Decode tok/s | Output tokens / generation time (per slot; aggregate) | p50/p95, long-output subset |
| MTP acceptance | Accepted draft tokens / draft tokens; per-round distribution | median/p90, accept/reject counts |
| VRAM/RAM | Peak and free at steady state; headroom = total − peak − OS/desktop reserve | per config, before/after |
| Task success | Verifier pass, not model self-report | per task, 10-task suite |
| Token cost | Prompt+completion tokens and model calls per task | per task/delegation |
| Stability | Crashes/leaks/trims/grows, recovery, rollback time | soak/recovery report |

Report the exact runner/engine/profile/quant pack for every throughput figure. Do not compare a stock llama.cpp/GGUF run to a Strata pack run as a model comparison; different runners, quant packs, and spill paths are different conditions. Do not present a production-log median as a controlled B0; it is observational. Do not present a 2-slot per-slot rate as interactive; report aggregate separately.

## 7. Context ladder and compression correctness protocols

**Context ladder:** a rung is clean only when the prompt is tokenizer-sized, the prefill is genuinely cold (unique nonce), the requested `max_tokens` was honored, the server task released with `truncated=0`, and memory/errors/content checks are acceptable. Otherwise `INVALID`/`UNVERIFIED`; do not advance or overwrite a prior valid result. Run the next rung only after the current is clean. Report the largest prompt actually run; mark full-cap prefill untested unless approved. Never lower the target, change quantization, or overwrite prior evidence to make a rung pass.

Current status: 16K historical derived PASS (task 26077; original JSON UNVERIFIED due the stale parser); 32K blocked by an external task (no inference sent); 64K/96K/128K not started. Do not claim 128K verified. The 9.3K baseline is preserved; the 16K original JSON is preserved untouched.

**Compression correctness:** force compression; verify key facts, tool pairing, no lost user turns, no orphaned tool calls, summary does not grow, protected head/tail preserved. Test 0.65/0.70/0.75 and `threshold_tokens` 49,152; keep `protect_last_n 20`, `min_tail_user_messages 3`, `max_attempts 3`. Note `prepare_ahead: true`, `checkpoint_required false`; enable checkpointing only with a v2-capable memory provider or a tested filesystem/task-journal recovery path. A `would_grow`/`insufficient_messages` abort is not a pass. The live 125,000 vs 49,152 inconsistency must be resolved/recorded before claiming a 125K compression path.

## 8. Safe implementation and rollback runbook

1. **Inventory/hashes:** `podman inspect q4xl-8082` (image digest, cmdline, env, mounts, restart policy), `/v1/models`, `nvidia-smi`, `free -g`, `df -h`, log size/hash, container start time. Back up inspect JSON, launch JSONs, Hermes config/env (redacted for repo), units/service.json, logs/offsets, and a SHA-256 manifest. Keep model weights/packs/caches untouched.
2. **Rollback drill (mocks first):** test the teardown/restore guard with mocks (`nvidia-smi`, `ss`, `fuser`, `pkill`, `pgrep`); assert non-zero abort, accurate status, and that the production port/profile never reaches a killer. Then verify the exact stop/start commands for the incumbent and candidate; confirm the port/VRAM free when the candidate stops; verify the old container can start and serve.
3. **Maintenance window:** stop `:8082` (`podman stop -t 30 q4xl-8082`), verify port/VRAM free, start the candidate on `:8082` with the exact flags, wait for `model loaded`/generation readiness (not just a listening port), run smoke (short + 16K + long output + one real task), then the matrix/task suite. Keep the old container intact; start it for rollback. For Strata, stop Q4_K_XL, start the profile with owner/instance guards, verify `/v1/models`/VRAM/smoke; do not run both.
4. **Shadow limitation:** a second full 36.2 GB model cannot fit on the current GPUs. Use a maintenance window or a smaller/CPU proxy for harness validation; do not claim a shadow A/B that the hardware cannot support.
5. **Compare:** paired per-rep deltas, per-row TTFT/decode/draft accept/reject, VRAM/RAM, task suite, compression/long-context. Apply the §3.3 decision gate. A total-time win with a TTFT regression is not a pass; a null result is a finding.
6. **Canary/promote:** if approved, point Hermes at the candidate for 30 min / a fixed task set while keeping the old profile ready; monitor errors/latency/tool success/compression/VRAM/RAM. Promote only with measured task success; update docs/GIT_STATUS; keep the old profile/process for instant rollback. 30-min canary + 24 h observation if promoting.
7. **Rollback:** stop candidate/new; verify port/VRAM free; start old container/profile with recorded cmdline/config; for Strata use `strata runtime start/stop --profile ... --if-owner-id/--if-instance-id` guards; for Hermes restore the backup and restart the gateway/unit if needed. Verify `/v1/models` id/context/status, a real non-empty completion, 10 smoke requests, one real task, GPU placement/VRAM, RAM/disk, no orphan processes/containers. If the candidate cannot be verified, roll back and report the blocker; never finish with production down.
8. **Blast radius:** `:8082` hands-off except the approved window; `:8081`/`:8080`/`:445`/`:8742`/DP-3/4 untouched. Do not run `:8081`/`:8082` benchmarks concurrently; do not run both LLMs on the 3060. Do not delete models/caches/configs/backups; do not overwrite production configs; do not add a port/manager unit without the recorded command/model.

## 9. Troubleshooting / null results / log interpretation

- **A null or noisy result is a finding:** keep the incumbent production config; do not apply a marginal winner without explicit approval. Do not re-run another matrix hoping for a winner; investigate the mechanism (cache hit/miss, CPU share, KV trim/grow, graph reallocs, draft acceptance, CPU contention).
- **Engine logs can contain several restarts:** identify the current process/startup before attributing a number. A low line from an earlier boot is not the current steady state. The current log includes a canceled task and short-output outliers; use the ≥100-token subset and paired reps.
- **A long-prompt TTFT spike with normal decode** is a first-token/scheduling stall, not prefill compute or prefix reuse. Check queue admission, chunked prefill boundaries, KV allocation/eviction, draft-scheduler initialization, and the prefill-to-decode handoff; instrument before interpreting.
- **A 4 GiB-class cgroup/memory guard can throttle the engine;** check the scope before blaming GPU/CPU. The current container has no such guard in the inspected cmdline, but the host/other processes can affect it.
- **A router/port 500 or a hang on the first request after a managed restart** can be transitional; re-read runtime status/log before restarting again. Do not loop restarts.
- **Do not infer GPU allocation from utilization alone:** check the engine log/cmdline and per-process VRAM. The 3060 Ti can show desktop compositing while the 3060 does inference, or vice versa.
- **Do not assume every GPU is used:** check the log for layer placement/CPU offload. The current Q4_K_XL uses both; the historical 8081 used both with 2 slots.
- **Do not time the first request:** model loading dominates. Use cold/warm semantics and unique nonces.
- **Do not set a short `max_tokens` on a reasoning model:** it may emit a long reasoning trace and an empty final answer; budget output generously or disable reasoning if the template supports it.
- **Do not compare a stock llama.cpp/GGUF run to a Strata pack run as a model comparison**; name the runner/engine/profile/quant pack for every figure.

## 10. Appendix: flag notes and sources

- `--moe-cache-mib` / `--moe-cache-cpu-share` / `-cmoe` / `--moe-cache-fit`: llama.cpp `docs/moe-cache.md` and manpages; the live log is authoritative for the resolved values. `--moe-cache-fit` computes from free VRAM and may choose `-lm none`/pinned host weights; the CPU share defaults to 0 and is not measured at load.
- `--spec-type draft-mtp` / `--spec-draft-n-max`: llama.cpp 1.2.0/spec docs; the live build is 1.2.0-dev. MTP acceptance varies by task; measure net tok/s, not acceptance alone.
- `--split-mode layer|row`, `-ot`/`--override-tensor`, `--ctk/-ctv`, `-fa`, `-ub`, `-b`, `-t/-tb`, `--parallel`: standard llama.cpp server flags; verify spelling/availability with `/app/llama-server --help` in the pinned image before use. The live image is `1.2.0-dev` commit `6a72ead81`.
- Strata flags: from the launch JSON/runtime correction; confirm tuning flags with `strata --help` / `strata launch --plan`. Do not guess a flag that aborts the launch.
- Sources: llama.cpp v1.2.0 release and PR #27861 / #30112 / discussion #24528; `docs/moe-cache.md`; manpages; Inovello expert-cache writeup; neurall/llama.cpp fork persistent-hot-expert notes; Hermes v1.1.1 release/kanban/compression docs; Agent Zero v2.16 release; Qwen4-35B-A3B model cards/Ollama tag; faster-whisper/Silero VAD/your-local-voice-assistant references. Public/vendor numbers are not this host's results.