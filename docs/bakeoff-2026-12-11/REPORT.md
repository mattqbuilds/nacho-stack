# Model Bake-Off Report — 2026-12-11

**Scope:** Text + vision accuracy probe of 3 downloaded candidates vs. production Qwen4 baseline.
**Verdict:** Both GGUF candidates scored **12/12** (text 8/8 + vision 4/4). SC117 **blocked** (evidence below). Production untouched and healthy throughout. **No promotion decisions made** — results await user review.

---

## Environment

| Item | Value |
|---|---|
| Host | Win11, Ryzen 5 5600X, 64 GB DDR4, RTX 3060 Ti 8GB (GPU0) + RTX 3060 12GB (GPU1) |
| Production | Strata `qwen4-35b-a3b-ud-iq4_xs` @ 127.0.0.1:8080, profile `launch-ud-iq4_xs-128k`, ctx 131072, images=true — **never stopped** (this Hermes session is served by it) |
| Candidate runtime | llama.cpp **b13004** (`C:\nacho-eval\llama-b13004\llama-server.exe`), `-ngl 0` (**CPU-only** — no VRAM headroom while production runs; GPU0 ~0.7 GB / GPU1 ~2.4 GB free) |
| Harness | `bench/text_probe.py` (8 deterministic Q&A tasks) + `bench/vision_probe.py` (4 synthetic 512×512 PNGs with known ground truth), pure stdlib, temp=0, max_tokens=512, 1 rep each |
| Reasoning note | Qwen4 and Inkling-2-Mini are reasoning models (~90+ reasoning tokens before answering); 512-token budget required — at 16 tokens all answers were empty (finish_reason=length). Qwen3-VL-8B-**Instruct** is non-thinking. |

## Results

| Model | Runtime | Text | Vision | Median text | Median vision |
|---|---|---|---|---|---|
| **Qwen4-35B-A3B IQ4_XS** (prod baseline) | Strata, GPU0+1, MTP | **8/8** | **4/4** | 0.70 s | 1.39 s |
| **AtomicChat Inkling-2-Mini AD-IQ2_M** + mmproj F16 (9.0 GB) | llama.cpp b13004, CPU | **8/8** | **4/4** | 9.24 s | 17.81 s |
| **Qwen3-VL-8B-Instruct Q4_K_M** + mmproj F16 (5.9 GB) | llama.cpp b13004, CPU | **8/8** | **4/4** | 0.89 s | 10.69 s |
| **SC117 Inkling-2-Mini SQ-10 abliterated** (10.5 GB) | Strata (inkling engine) | BLOCKED | BLOCKED | — | — |

Speed numbers are **not** comparable across rows (prod = GPU + speculative decoding; candidates = CPU-only). Accuracy is the comparable metric.

### Notable answers
- All candidates followed "reply with only the number/name" instructions exactly (no chatter).
- AtomicChat's reasoning was preserved in `reasoning_content` (llama-server logged "chat template supports preserving reasoning, enabled by default").

## Manifest open questions — resolved

1. **"Does AD-IQ2_M + F16 mmproj work together?"** → **YES.** Smoke-tested end-to-end: 4/4 vision pass on b13004 (merged-layout PR #32694 requirement satisfied by b13004 ≥ b12600). Projector is arch-bound, quant-bound combo confirmed fine in practice.
2. **Vision on text-only serving:** Qwen3-VL and AtomicChat both served text+vision from one llama-server instance with `--mmproj`; no separate text-only fallback needed.

## SC117 — blocked (evidence)

1. **No inkling engine installed.** `strata components engines`: only `q4_lite` 0.1.77 (in use) and 0.1.75.1, both cuda-cuda13. SC117 was verified against `strata-inkling` 0.1.65 / engine 0.2.19 — a different component lineage. Installing it is a production change gated on version-lineage verification (manifest constraint #4).
2. **Vision file version mismatch.** `strata scan` on the bundle: model found (SQ-10, 10.5 GB, size-match), but local Strata expects **`Inkling-2-Mini-Vision-v2.strata`** (0.6 GB, missing) while the bundle ships **`Inkling-2-Mini-Vision.strata`** (v1, from the strata-0.2.19 era). Direct evidence the bundle predates local Strata's vision format.
3. **No VRAM headroom.** SQ-10 needs ~10.5 GB; ~3.1 GB free total across both GPUs while production runs. Production cannot be stopped for the bake-off because the Hermes agent session is served by that exact endpoint — stopping it would kill the agent mid-task.
4. Scan said "can start" for the SQ-10 file — that is a *file-readiness* verdict only; actually serving it requires an inkling-capable engine, which is not installed.

**To unblock (user decision):** install/verify strata-inkling engine + obtain Vision-v2 file + free a GPU (temporarily stop production, or run on the Frigate Ubuntu box), then re-run `text_probe.py`/`vision_probe.py` against its Strata endpoint.

## Artifacts

- `C:\models\bakeoff\bench\text_probe.py`, `vision_probe.py` (pure stdlib, reusable)
- `C:\models\bakeoff\bench\results\{text,vision}_<label>.csv` + `.json` (per-task rows with answers/timings)
- `C:\models\bakeoff\bench\results\llama_atomicchat.log`, `llama_qwen3vl.log` (server logs)
- `C:\models\bakeoff\bench\test_images\` (4 PNGs, deterministic)
- Superseded: `vision_probe_pillow_deprecated.py.bak` (Pillow version — broken by venv contamination; do not use)

### Repro
```bash
# baseline (prod, already running)
python text_probe.py  --port 8080 --label qwen4-prod-baseline
python vision_probe.py --port 8080 --label qwen4-prod-baseline
# candidates (CPU-only, one at a time)
llama-server.exe -m <model.gguf> --mmproj <mmproj.gguf> -c 4096 -ngl 0 --port 8091
python text_probe.py  --port 8091 --label <label>
python vision_probe.py --port 8091 --label <label>
```

## Recommendation

Both candidates are viable multimodal replacements *at probe granularity*, but 12 synthetic probes is a smoke test, not a qualification. Before any promotion decision: run the full agent-eval sweep (C/L/I/M task suite, `nacho-eval` harness) on each candidate with production paused or on spare hardware, and compare against the Qwen4 baseline numbers from 2026-12-08. AtomicChat AD-IQ2_M is the most interesting (reasoning + vision at 9 GB) but IQ2_M quantization debt on a 35B-class architecture deserves the deeper eval. **Nothing was promoted; production remains the sole serving model.**