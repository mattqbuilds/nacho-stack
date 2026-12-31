# Voice TTS Benchmark — Piper vs Kokoro (CPU-only)

**Date:** 2026-12-30 · **Host:** Bazzite, AMD Ryzen 5 5600X (12 threads) · **Mode:** CPU-only (`CUDA_VISIBLE_DEVICES=""`, torch CPU wheel). GPU inference on 8082/8080 untouched.

## Test script

Fixed 3-sentence warm conversational sample (197 bytes):

> Hey there! Good to hear from you again.
> I just wrapped up the stack updates, and everything is looking pretty solid.
> Want me to walk you through what changed, or would you rather dive straight in?

Saved at `/var/srv/data/ai/tts-bench/test_script.txt` (sha256 `d3fbe3ca…44c56e0`, see `out/checksums.txt`).

## Results

| Voice | Engine | Wall time (synth) | Audio duration | RTF | Output size | Format | Verdict |
|---|---|---|---|---|---|---|---|
| en_US-lessac-medium | Piper 1.2.0 | 0.44 s infer (0.71 s wall incl. 0.24 s voice load) | 10.05 s (piper) / 10.85 s (ffprobe, incl. tail) | **0.0437** | 478,716 B | PCM16 22.05 kHz mono | **PASS** |
| bf_emma | Kokoro 0.9.4 (Kokoro-82M v1.0) | 11.44 s | 12.05 s | **0.949** | 578,444 B | PCM16 24 kHz mono | **PASS** |
| bf_alice | Kokoro 0.9.4 (Kokoro-82M v1.0) | 11.09 s | 12.075 s | **0.918** | 579,644 B | PCM16 24 kHz mono | **PASS** |

PASS = synthesized valid audio (ffprobe-verified, non-zero duration) + measured RTF. **Quality preference is pending user listening** — no subjective judgment made here.

- Piper RTF 0.0437 is from piper's own log (`infer=0.439s, audio=10.054s`); consistent with the pre-existing baseline of 0.042. Recomputed against ffprobe duration (10.85 s): 0.040.
- Kokoro RTF excludes one-time pipeline load (4.22 s bf_emma / 2.34 s bf_alice; includes first-use HF weight download on the bf_emma run).
- Kokoro is ~21× slower than Piper on this CPU but still ~1 s of compute per ~12 s of audio — viable for non-realtime/near-realtime use; Piper remains the low-latency option.

## WAV paths (for listening)

- `/var/srv/data/ai/tts-bench/out/piper_lessac_medium.wav`
- `/var/srv/data/ai/tts-bench/out/kokoro_bf_emma.wav`
- `/var/srv/data/ai/tts-bench/out/kokoro_bf_alice.wav`

SHA256 checksums: `/var/srv/data/ai/tts-bench/out/checksums.txt`

## Raw timings

```
piper (final run, 2026-12-30 10:36):
  Loaded voice in 0.237108 s
  Real-time factor: 0.043684 (infer=0.439212 s, audio=10.054240 s)
  wall (incl. process start): 0.71 s
  ffprobe: duration=10.854240 s, size=478716, pcm_s16le 22050 Hz mono

kokoro bf_emma:
  RESULT_JSON {"voice":"bf_emma","synth_wall_sec":11.4386,"pipeline_load_sec":4.2172,
   "audio_duration_sec":12.05,"rtf":0.9493,"samples":289200,"file_bytes":578444}
  ffprobe: duration=12.050 s, pcm_s16le 24000 Hz mono

kokoro bf_alice:
  RESULT_JSON {"voice":"bf_alice","synth_wall_sec":11.0898,"pipeline_load_sec":2.3426,
   "audio_duration_sec":12.075,"rtf":0.9184,"samples":289800,"file_bytes":579644}
  ffprobe: duration=12.075 s, pcm_s16le 24000 Hz mono
```

Logs: `/var/srv/data/ai/tts-bench/out/{piper_final.log,bf_emma.log,bf_alice.log}`

## Licenses

| Component | License | Source |
|---|---|---|
| Kokoro (Python pkg 0.9.4) | Apache 2.0 | PyPI package METADATA |
| Kokoro-82M weights (hexgrad) + bf_emma/bf_alice voices | Apache 2.0 | HF model tag `license:apache-2.0` (hexgrad/Kokoro-82M, sha f3ff3571…) |
| Piper (binary 1.2.0) | MIT | piper-tts upstream |
| Piper en_US-lessac-medium voice | Per-voice: trained on LESSAC Blizzard 2013 dataset; dataset license = University of Edinburgh / CSTR Blizzard 2013 materials license (not a standard OSS license) | Voice MODEL_CARD → https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html (the local `.onnx.json` carries no license field) |

## Environment / install notes

- Isolated venv: `/var/srv/data/ai/tts-bench/.venv` (Python 3.12, uv-managed). Kokoro weights cached in `/var/srv/data/ai/tts-bench/hf-cache` (314 MB total — well under budget).
- Disk pre-check: 51 GB free on `/var/srv/data` (≥20 GB threshold met).
- Pitfall 1: the ambient `PYTHONPATH` (Hermes venv, py3.14) leaked numpy into the bench venv → all runs use `env -u PYTHONPATH`.
- Pitfall 2: torch 2.16 removed `torch.jit.script`, breaking `curated-transformers` 0.1.1 (kokoro dep) → pinned `torch==2.6.0+cpu`.
- Piper binary: `/var/home/nacho/.local/share/piper/piper/piper`; voice: `/var/home/nacho/.local/share/piper/en_US-lessac-medium.onnx` (+ `.onnx.json`).
- Repro script: `/var/srv/data/ai/tts-bench/run_kokoro.py` (usage: `env -u PYTHONPATH CUDA_VISIBLE_DEVICES="" HF_HOME=…hf-cache .venv/bin/python run_kokoro.py <voice>`).

## Blockers

None. No BLOCKED items. No services restarted; no GPU/production/config touched.