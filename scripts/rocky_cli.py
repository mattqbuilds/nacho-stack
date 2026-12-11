"""Rocky TTS CLI for Hermes command provider.

Usage: python rocky_cli.py --text-file <in.txt> --out <out.wav> [--raw] [--speed 1.0]

Synthesizes in Rocky's voice (Project Hail Mary) via XTTS v2 zero-shot
cloning using the scrubbed training reference in assets/.

Intended interpreter: C:/Users/sidur/tts-env-311/Scripts/python.exe
(has coqui-tts 0.25.3 + cached xtts_v2 model + CUDA torch 2.6.0+cu124).
"""
import argparse
import json
import os
import re
import subprocess
import sys

os.environ["COQUI_TOS_AGREED"] = "1"
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

# Harden against PYTHONPATH contamination: the Hermes runtime injects a
# different venv's site-packages (whose torch has broken C extensions) ahead
# of this interpreter's own. Drop PYTHONPATH entries from sys.path so torch
# and TTS resolve from tts-env-311. Without this, the in-process fallback
# imports the wrong torch and dies with "Failed to load PyTorch C extensions"
# whenever the warm server is unreachable.
_pp = os.environ.get("PYTHONPATH", "")
if _pp:
    _drop = {os.path.normcase(os.path.normpath(p)) for p in _pp.split(os.pathsep) if p}
    sys.path = [p for p in sys.path
                if os.path.normcase(os.path.normpath(p)) not in _drop]

ROCKY_DIR = r"C:\Users\sidur\rocky-tts"
REFERENCE = os.path.join(ROCKY_DIR, "assets", "rocky_training_audio_scrubbed.wav")
MODEL = "tts_models/multilingual/multi-dataset/xtts_v2"


SERVER_URL = "http://127.0.0.1:59720"


def _server_available():
    try:
        import urllib.request
        with urllib.request.urlopen(f"{SERVER_URL}/health", timeout=2):
            return True
    except Exception:
        return False


def _synthesize_via_server(text, out_path):
    import urllib.request
    payload = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(
        f"{SERVER_URL}/",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        wav = resp.read()
    if not wav:
        return False
    with open(out_path, "wb") as f:
        f.write(wav)
    return True


def _split_text(text, max_chars=110):
    """Split text into speech-friendly chunks of <= ~max_chars each.

    XTTS v2 produces dead-zone silence (1-5s gaps) on longer inputs, so long
    text is split at sentence boundaries (then clause boundaries when a single
    sentence is too long) and synthesized chunk-by-chunk. Short text returns a
    single-element list and takes the unchanged single-shot path.
    """
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    chunks, current = [], ""
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        candidate = (current + " " + sent).strip() if current else sent
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        if len(sent) <= max_chars:
            current = sent
            continue
        # Single sentence too long: split after commas / before conjunctions.
        parts = re.split(r'(?<=[,;:])\s+|\s+(?=\b(?:and|but|so|because)\b)', sent)
        sub = ""
        for part in parts:
            cand = (sub + " " + part).strip() if sub else part
            if len(cand) <= max_chars:
                sub = cand
            else:
                if sub:
                    chunks.append(sub)
                sub = part
        current = sub
    if current:
        chunks.append(current)
    # Merge a degenerate short trailing chunk (e.g. a lone ". Statement." tag)
    # into the previous one: XTTS stretches a 1-word chunk into a dead zone and
    # short chunks skip the re-roll guard, so tiny tails are worse than merged.
    if len(chunks) >= 2 and len(chunks[-1]) < 25:
        chunks[-2] = (chunks[-2] + " " + chunks[-1]).strip()
        chunks.pop()
    return chunks


def _trim_silence(data, sr, pad_win=2):
    """Trim leading/trailing silence so concatenated chunks don't accumulate
    dead air. Keeps `pad_win` 25ms windows of padding around the voiced span."""
    import numpy as np
    win = max(1, int(sr * 0.025))
    nw = len(data) // win
    if nw < 2:
        return data
    frames = data[:nw * win].reshape(nw, win)
    rms = np.sqrt((frames ** 2).mean(axis=1))
    thr = max(float(rms.max()) * 0.12, 0.008)
    idx = np.where(rms > thr)[0]
    if len(idx) == 0:
        return data
    a = max(0, idx[0] - pad_win) * win
    b = min(len(data), (idx[-1] + 1 + pad_win) * win)
    return data[a:b]


def _concat_wavs(paths, out_path, pause_sec=0.30):
    """Concatenate WAV chunks with a short pause between each. Returns True on
    success, False if analysis/IO fails or sample rates mismatch (caller then
    falls back to single-shot synthesis)."""
    try:
        import soundfile as sf
        import numpy as np
    except Exception:
        return False
    segs, sr = [], None
    for p in paths:
        try:
            data, rate = sf.read(p, dtype="float32")
        except Exception:
            return False
        if data.ndim > 1:
            data = data.mean(axis=1)
        if sr is None:
            sr = rate
        elif rate != sr:
            return False
        segs.append(_trim_silence(data, rate))
    if not segs or sr is None:
        return False
    pause = np.zeros(int(sr * pause_sec), dtype="float32")
    out = []
    for i, s in enumerate(segs):
        out.append(s)
        if i < len(segs) - 1:
            out.append(pause)
    try:
        sf.write(out_path, np.concatenate(out), sr)
        return True
    except Exception:
        return False


def apply_speed(wav_path, speed):
    """Time-stretch with ffmpeg atempo (same approach as rocky_say.py)."""
    if abs(speed - 1.0) < 0.01:
        return
    tmp = wav_path + ".speed.tmp.wav"
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path,
         "-filter:a", f"atempo={speed}", tmp],
        capture_output=True,
    )
    if r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 0:
        os.replace(tmp, wav_path)
    elif os.path.exists(tmp):
        os.unlink(tmp)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--text-file", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--voice", default="rocky",
                   help="accepted for Hermes compatibility; Rocky reference is built in")
    p.add_argument("--speed", type=float, default=1.0,
                   help="playback speed via ffmpeg atempo (default 1.0)")
    p.add_argument("--raw", action="store_true",
                   help="skip the Rocky-speak text transform, speak text as-is")
    p.add_argument("--no-rvc", action="store_true",
                   help="skip the RVC post-pass and use raw XTTS (faster, more artifacts)")
    args = p.parse_args()

    with open(args.text_file, encoding="utf-8") as f:
        text = f.read().strip()
    if not text:
        print("empty text", file=sys.stderr)
        sys.exit(1)

    if not os.path.exists(REFERENCE):
        print(f"Error: Rocky reference not found: {REFERENCE}", file=sys.stderr)
        sys.exit(1)

    if not args.raw:
        sys.path.insert(0, ROCKY_DIR)
        from rocky_say import rocky_transform
        transformed = rocky_transform(text)
        if transformed != text:
            print(f"Rocky-speak: {transformed}", file=sys.stderr)
        text = transformed

    # Prefer the warm XTTS server (near-instant synthesis). Try it DIRECTLY
    # instead of gating on the 2s health probe: that probe was intermittently
    # aborting (WinError 10053) even when the server was up and fast, which
    # dropped us into the slow in-process path (~49s for 23s of audio vs ~13s
    # via server). A direct POST fails fast (ConnectionRefused) when the server
    # is truly down, so the separate health check was redundant. Only fall back
    # to in-process generation when the server can't actually synthesize.
    # Choppiness guard: XTTS rolls are stochastic — the same text can come out
    # smooth (fast, few pauses) or chopped (slow, gaps between words). Measure
    # seconds-per-word and re-roll once if the take is too slow, keeping the
    # better of the two. Skip the guard for very short text (rate is noisy).
    def _wav_duration(path):
        try:
            import soundfile as sf
            return sf.info(path).duration
        except Exception:
            pass
        try:
            import wave
            with wave.open(path, "rb") as w:
                return w.getnframes() / float(w.getframerate())
        except Exception:
            return None

    def _wav_chop_score(path):
        """Count interior silence gaps >= 0.30s (dead air between words).
        Returns (gap_count, max_gap_sec), or (None, None) if analysis fails.
        Natural sentence pauses are short and few; choppiness shows up as a
        dead-zone pause (>=0.9s) or many fragments (>=8)."""
        try:
            import soundfile as sf
            import numpy as np
            data, sr = sf.read(path, dtype="float32")
            if data.ndim > 1:
                data = data.mean(axis=1)
            if len(data) < sr // 4:
                return (0, 0.0)
            win = max(1, int(sr * 0.025))
            nw = len(data) // win
            if nw < 2:
                return (0, 0.0)
            frames = data[:nw * win].reshape(nw, win)
            rms = np.sqrt((frames ** 2).mean(axis=1))
            # Robust threshold: 12% of peak RMS (not 5%, which lets quiet tails
            # count as voiced and fragments real gaps). Floor at 0.008 to avoid
            # noise-floor flicker in very quiet takes.
            thr = max(float(rms.max()) * 0.12, 0.008)
            voiced = rms > thr
            idx = np.where(voiced)[0]
            if len(idx) < 2:
                return (0, 0.0)
            # Measure gaps across the FULL span from first to last voiced window,
            # but do NOT trim leading/trailing silence (that's handled by the
            # caller if needed; here we want all interior dead zones).
            seg = voiced[idx[0]:idx[-1] + 1]
            gap_count, max_gap = 0, 0.0
            i, n = 0, len(seg)
            while i < n:
                if not seg[i]:
                    j = i
                    while j < n and not seg[j]:
                        j += 1
                    glen = (j - i) * 0.025
                    if glen >= 0.30:
                        gap_count += 1
                        if glen > max_gap:
                            max_gap = glen
                    i = j
                else:
                    i += 1
            return (gap_count, max_gap)
        except Exception:
            return (None, None)

    def _best_take(speech_text, out_path):
        """Synthesize one text to out_path with the chop re-roll guard.
        Returns (ok, rate, rvc_applied). ok=False means the server gave no audio."""
        wc = len(speech_text.split())
        n_att = 4 if wc >= 6 else 1
        best_path, best_score, best_rate, rvc_applied = None, None, None, False
        for attempt in range(n_att):
            attempt_path = out_path if attempt == 0 else out_path + ".reroll"
            if not _synthesize_via_server(speech_text, attempt_path):
                continue  # server gave no audio; try again or fall through
            if not args.no_rvc:
                # RVC post-pass: converts the raw XTTS take into the trained
                # Rocky voice (fewer artifacts by ear, decided 2026-12-09).
                try:
                    sys.path.insert(0, ROCKY_DIR)
                    from rocky_say import rvc_convert
                    with open(attempt_path, "rb") as f:
                        raw_wav = f.read()
                    converted = rvc_convert(raw_wav)
                    if converted:
                        with open(attempt_path, "wb") as f:
                            f.write(converted)
                        rvc_applied = True
                    else:
                        print("RVC conversion failed, keeping raw XTTS audio", file=sys.stderr)
                except Exception as e:
                    print(f"RVC post-pass unavailable ({type(e).__name__}: {e}), keeping raw XTTS", file=sys.stderr)
            dur = _wav_duration(attempt_path)
            rate = (dur / wc) if dur and wc else None
            gap_count, max_gap = _wav_chop_score(attempt_path)
            # Choppy = a dead-zone pause (>=0.9s) or too many fragments (>=8).
            # Natural sentence pauses (<0.9s, few) are fine and won't re-roll.
            choppy = max_gap is not None and (max_gap >= 0.90 or gap_count >= 8)
            note = []
            if rate:
                note.append("%.2fs/w" % rate)
            if gap_count is not None:
                note.append("%d gaps" % gap_count)
                if max_gap >= 0.30:
                    note.append("max %.2fs" % max_gap)
            print("roll %d: %s%s" % (attempt + 1, ", ".join(note) if note else "unknown",
                                     " CHOPPY" if choppy else ""), file=sys.stderr)
            if not choppy:
                best_path, best_rate = attempt_path, rate
                break  # acceptable take, don't re-roll
            # Choppy take: remember the least-bad one in case all rolls are bad.
            score = (max_gap, gap_count) if max_gap is not None else None
            if score is not None and (best_score is None or score < best_score):
                best_score, best_path, best_rate = score, attempt_path, rate
            elif best_path is None:
                best_path, best_rate = attempt_path, rate  # analysis failed; keep first
        if best_path is None:
            return (False, None, False)
        if best_path != out_path:
            os.replace(best_path, out_path)
        leftover = out_path + ".reroll"
        if os.path.exists(leftover) and leftover != out_path:
            os.unlink(leftover)
        return (True, best_rate, rvc_applied)

    word_count = len(text.split())
    # XTTS v2 produces dead-zone silence (1-5s gaps that re-rolls don't fix) on
    # longer inputs, so text over ~30 words is synthesized in short sentence
    # chunks and concatenated with brief pauses. Short text keeps single-shot.
    chunks = _split_text(text) if word_count > 30 else [text]
    try:
        if len(chunks) > 1:
            tmp_paths, last_rate, rvc_any, all_ok = [], None, False, True
            for ci, chunk in enumerate(chunks):
                tmp = "%s.chunk%d" % (args.out, ci)
                ok, rate, rvc_applied = _best_take(chunk, tmp)
                rvc_any = rvc_any or rvc_applied
                if not ok:
                    all_ok = False
                    break
                tmp_paths.append(tmp)
                if rate is not None:
                    last_rate = rate
            if all_ok and tmp_paths and _concat_wavs(tmp_paths, args.out):
                for t in tmp_paths:
                    try:
                        os.unlink(t)
                    except OSError:
                        pass
                apply_speed(args.out, args.speed)
                rs = ("%.2fs/word" % last_rate) if last_rate is not None else "unknown"
                print(f"wrote {args.out} (voice=rocky, device=server, rvc={rvc_any}, {rs}, raw={args.raw}, chunks={len(tmp_paths)})")
                return
            for t in tmp_paths:
                try:
                    os.unlink(t)
                except OSError:
                    pass
            print("Chunked synthesis failed, falling back to single-shot", file=sys.stderr)
        # Single-shot path (short text, or chunked-path fallback).
        ok, rate, rvc_applied = _best_take(text, args.out)
        if ok:
            apply_speed(args.out, args.speed)
            rs = ("%.2fs/word" % rate) if rate is not None else "unknown"
            print(f"wrote {args.out} (voice=rocky, device=server, rvc={rvc_applied}, {rs}, raw={args.raw})")
            return
        print("Server synthesis returned no audio", file=sys.stderr)
    except Exception as e:
        print(f"Server path failed ({type(e).__name__}: {e})", file=sys.stderr)

    # Fail fast: never load torch/TTS in-process. An in-process XTTS load is an
    # ~80s model load that contends for VRAM/RAM with the resident servers
    # (measured 2026-12-10). The XTTS server is kept resident by rocky.bat;
    # a failure here must surface immediately so the caller can react.
    sys.exit(1)


if __name__ == "__main__":
    main()