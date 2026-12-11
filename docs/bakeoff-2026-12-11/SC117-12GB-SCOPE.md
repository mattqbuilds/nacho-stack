# SC117 Unblock Scope + 12 GiB Daily-Driver Fit Matrix

Date: 2026-12-11 · Scope ref: `REPORT.md` (same folder) · Hardware target: **RTX 3060 12 GiB (single card)**

## Goal

Find the best daily-driver model that fits on the 12 GiB card alone (Windows/WDDM), and scope exactly what it takes to get SC117 (abliterated Inkling-2-Mini SQ-10) testable.

## 1. The 12 GiB fit matrix

12288 MiB total; ~11.0–11.5 GiB usable after WDDM/display overhead. Weight sizes from verified manifests.

| Candidate | Weights | + Vision | Headroom left | Verdict on 12 GiB |
|---|---|---|---|---|
| Qwen4-35B IQ4_XS (current prod) | ~19–20 GiB | 0.6 GiB | negative | ❌ Structurally excluded — needs both GPUs (current dual-GPU split: 7.1 + 9.8 GiB) |
| Qwen3-VL-8B Q4_K_M | 4.68 GiB | 1.08 GiB | ~5.3 GiB | ✅ Comfortable — 32K+ ctx headroom |
| AtomicChat Inkling-2-Mini AD-IQ2_M (GGUF) | 8.07 GiB | 0.61 GiB | ~2.3 GiB | ✅ Fits — ~8–16K ctx |
| SC117 Inkling-2-Mini SQ-10 abliterated (.strata) | 9.75 GiB | 0.59 GiB | ~0.7 GiB | ⚠️ Tight — vendor claims 8–12 GiB cards w/ fp8 KV + expert options; realistic ~8–16K ctx, WDDM-spill risk above that |
| SC117 SQ-15 / SQ-20 | 13.4 / 18.0 GiB | — | negative | ❌ Don't bother |

**Key fact:** AtomicChat AD-IQ2_M and SC117 SQ-10 are the *same base model* — Inkling-2-Mini, 26.4B total / **5.4B active** MoE (3 loop passes, 128 experts). SC117 = Strata SQ-10 quant + refusal ablation + built-in DSpark drafter. AtomicChat = GGUF IQ2_M, no drafter. Because only 5.4B params are active per token, GPU decode speed behaves like a ~5–6B dense model despite the 26.4B footprint. Quantization debt differs: IQ2_M ≈ 2.6 bpw vs SQ-10 ≈ 3.0 bpw on 26.4B weights.

## 2. SC117 unblock scope

### Key finding (2026-12-11)

Strata 0.2.29 (control 0.1.78) **natively knows the inkling family**: `strata models explain SQ-10` → `inkling-2-mini/SQ-10 (folder tag inkling-2-mini-sq-10)`, data dir `C:\Users\sidur\AppData\Local\Strata\Strata-data\models\inkling-2-mini`. `strata launch --family inkling-2-mini --model SQ-10` is the supported install path. The engine (`strata-inkling`, requires **0.1.65+** per bundle README) comes through official distribution — not a scavenger hunt. Local install currently has only `q4_lite` engines (0.1.77 / 0.1.75.1).

### Steps

1. **Dry run (read-only):** `strata launch --family inkling-2-mini --model SQ-10 --plan --no-tui` — see exactly what it would download (engine? model too?) before committing bytes. Disk is fine either way (767 GB free); official model would be ~10–18 GiB extra.
2. **Engine install:** via `strata launch` (fetches current strata-inkling; README says 0.1.65+, SC117 verified on 0.1.65 w/ engine 0.2.19 — newer should be lineage-OK but verify). Then `strata components plan` / `verify` on the downloaded package manifest; run the engine's `--selfcheck --verify-hash` per bundle README.
3. **Vision-v2 asset:** `strata downloads add "C:/models/bakeoff/SC117-Inkling-2-Mini-abliterated-Strata" --optional` → fetches the missing `Inkling-2-Mini-Vision-v2.strata` (0.6 GiB) that `strata scan` flags. (Bundle ships v1 `Inkling-2-Mini-Vision.strata`; local Strata expects v2. `scan` says "can start" without it — text-only mode is a valid fallback that also saves 0.59 GiB.)
4. **Config:** copy bundle template `configs/strata-inkling-2-mini-sq-10-abliterated.json`; changes for this box:
   - `--native` → SC117 SQ-10 file (or `--model-path` to skip official model download)
   - `--vision` → downloaded Vision-v2 (or omit for text-only)
   - `--max-context 8192..16384` (template says 32768 — that's for bigger cards; 12 GiB can't hold 32K KV + 10.34 GiB weights)
   - `--kv fp8` **mandatory** (k8v8/k8v4 crash on inkling 0.1.65 per bundle notes)
   - `--draft dspark` (built-in speculative drafter — keep on)
   - port 8102, `--gpu` the 3060 (index 1)
   - MoE fit options if OOM/spill: `--expert-vram GiB`, `--expert-skip`, `--vram-budget-gib`, `--resident-experts`
5. **Test window (production down):** `strata runtime stop launch-ud-iq4_xs-128k` → start SC117 → text_probe + vision_probe + tok/s (decode/prefill) + ctx ceiling before spill → `strata runtime start launch-ud-iq4_xs-128k` → verify 8080 health. Never edit the prod launch config; profile-name rule per `strata-profile-restart` skill.

### Risks

| Risk | Mitigation |
|---|---|
| Engine lineage (0.1.65-verified pack on newer engine) | `components plan/verify`, `--selfcheck --verify-hash`; worst case pin via `components install-file` if an older package is obtainable |
| WDDM spill / OOM on 12 GiB | 8–16K ctx, fp8 KV, expert options, or text-only (−0.59 GiB) |
| Vision-v2 unavailable from download feed | Text-only test first; vision is optional for the daily-driver question |
| Download size/time if launch pulls official model too | `--model-path` at SC117 file; `--plan` first to confirm |

**Time estimate:** 30–60 min if the engine path is clean; longer if lineage issues appear.

## 3. Recommended 12 GiB eval window (one session, prod down)

Cheapest/most informative first:

1. **Qwen3-VL-8B Q4_K_M** — llama.cpp b13004, `-ngl 99`, port 8092. ~20 min. Zero install work; files on disk. Measures: decode/prefill tok/s, 12-probe, vision 4-probe, ctx ceiling.
2. **AtomicChat AD-IQ2_M** — port 8091, same treatment. ~20 min. Files on disk.
3. **SC117 SQ-10** — after engine install. ~40–60 min incl. install. Same probes + `strata bench`.

Decision rule: best = highest agent-quality (C/L/I/M subset if probes tie) at ≥30 tok/s decode within 12 GiB; tiebreakers: vision quality, ctx headroom, install fragility.

## 4. Honest pre-window ranking

- **Qwen3-VL-8B Q4_K_M** — current leader for "best on 12 GiB": only candidate with comfortable fit + proven 12/12 smoke + native vision + zero install work. GPU numbers pending.
- **Inkling-2-Mini (either quant)** — dark horse: 5.4B-active MoE could decode faster than an 8B dense; SC117 adds abliteration + DSpark. But quality past smoke is unproven at ~2.6–3 bpw on 26.4B, and SC117 needs the engine work above.
- **Qwen4-35B IQ4_XS** — quality/speed champion (~80 tok/s w/ MTP) but structurally excluded from single-12GiB. Stays primary per 2026-12-11 decision unless the daily-driver slot actually moves to the 3060.

## 5. Decision points (user)

1. Does the daily-driver slot move to the 3060 12 GiB, or does Qwen4-35B stay dual-GPU primary with 12 GiB candidates as fallback/secondary?
2. Run the eval window now (~1.5–2.5 h for all three, prod down during each test)?
3. SC117: worth the engine install for abliteration + DSpark, or skip it and test the two GGUFs only?
