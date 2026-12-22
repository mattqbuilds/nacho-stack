# DECISIONS.md

Key choices made during the 2026-12-22 JARVIS deployment, with alternatives rejected.

## 1. Strata as the primary inference engine

**Decision:** Use Strata 0.2.37 with the official Qwen4-35B-A3B Compact-v3 pack.

**Why:** The task targets Strata 0.2.37 and the `strata-engine/Qwen4-35B-A3B-Strata` repository. Strata manages the proprietary `.strata` pack, required PLE lookup table, MTP sidecar, vision projector, and profile/runtime lifecycle in one place. It also exposes an OpenAI-compatible endpoint directly to Hermes.

**Rejected:** Continuing with the stale llama/Gemma-only baseline as primary, or mixing a different engine. The llama installation was retained only as the single Gemma fallback.

## 2. Compact-v3, not Balanced or Ultra

**Decision:** `Compact` tier, 65,536 context, INT8 KV, PLE Q4, MTP on.

**Why:** The 12GB RTX 3060 is the primary card. Compact is the tier that fits the intended VRAM/RAM budget with the required PLE table. Balanced/Ultra are larger and would pressure the 12GB card. The model README documents Compact drift (89.288%) and KL (0.213052) versus Ultra on a single 36-prompt set; that is a quality/fit tradeoff, not a claim of general equivalence.

**Note:** The CLI name is `Compact`; `Compact-v3` is the HF filename. Always pass `--family qwen4-35b-a3b` — `--model Compact` alone can resolve to an unrelated family.

## 3. 64K context and INT8 KV

**Decision:** `--context 65536 --kv int8`, MTP enabled, vision enabled.

**Why:** The task specifies 64K. INT8 KV reduces memory pressure; MTP is a release default and improves decode; vision is part of the selected profile. `--tune skip` avoided a long first-run tuning pass; `--retune` is available later.

**Verified:** `/v1/models` reports `context_length: 65536`; the engine reports 65,536 max context.

## 4. Gemma 4 12B as the only fallback

**Decision:** One fallback entry, Gemma 4 12B QAT via llama.cpp. No other fallback provider.

**Why:** The task names Gemma as the only fallback. Keeping a single fallback avoids ambiguity and preserves the existing model files and launch configuration.

**Change made:** Gemma's serving context was raised from 32,768 to 65,536. Hermes requires a compression/fallback model with at least 64K context, and a simple Hermes prompt was ~38K tokens, exceeding the old 32K window. The model files, quant, split mode, and KV cache were unchanged; only the serving context changed. The model's trained window is 262,144.

## 5. Same port 8080 with exclusive failover

**Decision:** Primary and fallback share `127.0.0.1:8080`; the failover procedure stops Strata before starting Gemma.

**Why:** Running both models on the 3060 simultaneously was explicitly disallowed unless measured VRAM proved it safe. It did not: the Gemma split uses ~12.6 GB across both cards, and the Strata primary uses ~11.2 GB on the 3060 alone. Exclusive operation avoids contention.

**Consequence:** Hermes' fallback entry points at the same URL. It is a client-side fallback; the operator/script must perform the service swap. Hermes cannot start a service itself.

## 6. Hermes compression protections left at 20/3

**Decision:** Keep `protect_last_n: 20` and `protect_first_n: 3`; do not lower them for the probe.

**Why:** The protections preserve recent turns and the pinned head, which is the point of the requirement. Lowering them to force a probe would weaken production behavior. The probe instead used a long transcript with the compressible document outside both windows.

**Result:** Automated commits were not achieved in CLI-resumed sessions; the limitation is documented. A gateway/TUI path or a version update is the next test.

## 7. Piper only; no STT/VAD installation

**Decision:** Keep Piper 1.2.0 and the lessac medium model. Do not download an STT model or add a VAD service.

**Why:** The task says audit existing voice services before changing anything and preserve working configuration. The faster-whisper base cache is incomplete (no model weights), and no VAD service is installed. Adding STT/VAD would be new scope, not preservation. TTS is verified; STT/VAD are recorded as pre-existing gaps.

## 8. Documentation before commit

**Decision:** Update `README.md` and `docs/architecture.md` to the Linux/JARVIS reality, and add `docs/jarvis/` workspace files. Commit only intended task files; leave pre-existing untracked `PLAN_JARVIS_STRATA.md` and `install.sh` untouched.

**Why:** The old README/architecture described Windows, a different model, different ports, and the wrong GPU order. Continuing to document that would make the repo misleading. The untracked plan/installer are not part of this commit and were not discarded.