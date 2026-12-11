#!/usr/bin/env python3
"""
rocky_say — Text-to-speech using Rocky's cloned voice (Project Hail Mary)

Transforms input text into Rocky's speech patterns, then synthesizes audio
using XTTS v2 / YourTTS voice cloning. Rocky is the Eridian alien from
Andy Weir's Project Hail Mary, voiced by James Ortiz in the 2026 film.

USAGE
-----
    python rocky_say.py "Hello, how are you doing today?"
    python rocky_say.py -s 1.0 "Slower, normal TTS speed"
    python rocky_say.py -m xtts "Try XTTS instead of YourTTS"
    python rocky_say.py -o output.wav "Save to file"
    python rocky_say.py --raw "Skip text transform, speak exactly this"
    python rocky_say.py --transform-only "Just show Rocky-speak, no audio"
    python rocky_say.py --server start|stop|status
    echo "some text" | python rocky_say.py

VOICE MODELS
------------
    yourtts (default, recommended)
        YourTTS zero-shot voice cloning. Best quality, ~2s generation.

    xtts
        XTTS v2 zero-shot voice cloning. Good quality, ~3s with server,
        ~22s cold start.

    rvc
        XTTS v2 + RVC v2 voice conversion (trained model, 300 epochs).

CREDITS
-------
    Original script & voice assets by Pedram Amini
    Blog: https://pedsidian.pedramamini.com/Claude/Blog/2026-03-28-rocky-voice-clone
    Gist: https://gist.github.com/pedramamini/fa5f6ef99dae79add220188419230642

LICENSE
-------
    Rocky's voice design is IP of the film's production company.
    XTTS v2 is under Coqui's non-commercial CPML license.
    This tool is for personal, non-commercial use only.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

# Harden against PYTHONPATH contamination: the Hermes runtime injects its own
# venv's site-packages (numpy/torch built for a different Python) ahead of this
# venv's packages, which breaks every torch/numpy import with
# "No module named 'numpy._core._multiarray_umath'". Filter sys.path AND drop
# the variable so spawned children (e.g. --server start) inherit a clean env.
_pp = os.environ.pop("PYTHONPATH", "")
if _pp:
    _drop = {os.path.normcase(os.path.normpath(p)) for p in _pp.split(os.pathsep) if p}
    sys.path = [p for p in sys.path
                if os.path.normcase(os.path.normpath(p)) not in _drop]

# === CONFIGURATION ===
# Project-local paths (everything lives in this repo folder)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(SCRIPT_DIR, "assets")
REFERENCE   = os.path.join(ASSETS_DIR, "rocky_training_audio_scrubbed.wav")
RVC_MODEL   = os.path.join(ASSETS_DIR, "rocky_voice.pth")
RVC_DIR     = os.environ.get("RVC_WEBUI_DIR", r"C:\Users\sidur\RVC-WebUI")
VENV_DIR    = os.path.join(SCRIPT_DIR, "venv")
LOGS_DIR    = os.path.join(SCRIPT_DIR, "logs")
SERVER_PORT = 59720
SERVER_PID  = os.path.join(LOGS_DIR, "rocky_server.pid")
# Written by server_stop() so rocky_supervisor.py does not immediately
# restart a server the user deliberately stopped. Cleared by server_start().
MANUAL_STOP_MARKER = os.path.join(LOGS_DIR, "rocky_server.manual_stop")

os.makedirs(LOGS_DIR, exist_ok=True)

# Detect OS
IS_WINDOWS = sys.platform == "win32"
IS_MAC     = sys.platform == "darwin"

def _venv_python():
    """Return the Python executable inside the local venv."""
    if IS_WINDOWS:
        p = os.path.join(VENV_DIR, "Scripts", "python.exe")
    else:
        p = os.path.join(VENV_DIR, "bin", "python3")
    return p if os.path.exists(p) else sys.executable


def _port_owner_pids(port):
    """PIDs of processes LISTENING on the given TCP port (Windows netstat).

    Needed because the recorded server pid can point at a launcher shim whose
    real listener is a child process; killing only the recorded pid orphans
    the listener and leaves the port held.
    """
    pids = set()
    if not IS_WINDOWS:
        return pids
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True, text=True, timeout=10,
        ).stdout
    except Exception:
        return pids
    for line in out.splitlines():
        parts = line.split()
        # TCP  <local-addr>  <foreign-addr>  LISTENING  <pid>
        if (len(parts) >= 5 and parts[0].upper() == "TCP"
                and parts[3].upper() == "LISTENING"
                and parts[1].rsplit(":", 1)[-1] == str(port)):
            try:
                pids.add(int(parts[4]))
            except ValueError:
                pass
    pids.discard(0)
    return pids


def _kill_process_tree(pid):
    """Force-kill a process and all of its children (Windows taskkill /T)."""
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.kill(int(pid), 9)
        except Exception:
            pass


def _tts_python():
    """Python that actually has coqui-tts (TTS package) installed.

    The rocky venv has no coqui-tts; tts-env-311 does (plus cached xtts_v2).
    Used by generate_standalone/generate_yourtts so they don't silently fail.
    """
    p = r"C:\Users\sidur\tts-env-311\Scripts\python.exe"
    return p if os.path.exists(p) else _venv_python()


# === TEXT TRANSFORM: English → Rocky-speak ===

ARTICLES = {'a', 'an', 'the'}
AUXILIARIES = {'is', 'are', 'was', 'were', 'will', 'would', 'should', 'could',
               'do', 'does', 'did', 'has', 'have', 'had', 'am', 'been', 'being'}
CONTRACTIONS = {
    "i'm": "I",
    "i've": "I",
    "i'll": "I",
    "i'd": "I",
    "you're": "you",
    "you've": "you",
    "you'll": "you",
    "we're": "we",
    "we've": "we",
    "we'll": "we",
    "they're": "they",
    "they've": "they",
    "they'll": "they",
    "he's": "he",
    "she's": "she",
    "it's": "it",
    "that's": "that",
    "there's": "there",
    "what's": "what",
    "don't": "no",
    "doesn't": "no",
    "didn't": "no",
    "can't": "no can",
    "cannot": "no can",
    "won't": "no will",
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "haven't": "no have",
    "hasn't": "no have",
    "hadn't": "no have",
}

EMPHASIS_MAP = {
    'amazing': 'amaze amaze amaze',
    'wonderful': 'amaze amaze amaze',
    'incredible': 'amaze amaze amaze',
    'fantastic': 'amaze amaze amaze',
    'excellent': 'good good good',
    'great': 'good good good',
    'terrible': 'bad bad bad',
    'awful': 'bad bad bad',
    'horrible': 'bad bad bad',
    'happy': 'happy happy happy',
    'excited': 'happy happy happy',
    'sad': 'sad sad sad',
    'upset': 'sad sad sad',
    'angry': 'angry angry angry',
    'furious': 'angry angry angry',
    'confused': 'confuse confuse confuse',
    'scared': 'scared scared scared',
    'afraid': 'scared scared scared',
    'dangerous': 'danger danger danger',
    'important': 'important',
    'interesting': 'interesting',
    'understand': 'understand',
    'absolutely': 'yes yes yes',
    'definitely': 'yes yes yes',
    'certainly': 'yes yes yes',
    'impossible': 'no can. No no no',
    'unfortunately': 'sad.',
    # MK-3 signature triples (section 3): emotion/apology/intensity words
    'ready': 'ready ready ready',
    'sorry': 'apology apology apology',
    'apology': 'apology apology apology',
    'dirty': 'dirty dirty dirty',
    'clean': 'clean clean clean',
    'tired': 'tired tired tired',
    'slow': 'slow slow slow',
    'fast': 'fast fast fast',
    'perfect': 'perfect perfect perfect',
    'wrong': 'wrong wrong wrong',
    'broken': 'broken broken broken',
    'fixed': 'fixed fixed fixed',
    'working': 'working working working',
    'hungry': 'hungry hungry hungry',
    'thirsty': 'thirsty thirsty thirsty',
    'sleepy': 'sleepy sleepy sleepy',
    'grumpy': 'grumpy grumpy grumpy',
    'stupid': 'stupid stupid stupid',
    'smart': 'smart smart smart',
    'clever': 'smart smart smart',
    'cold': 'cold cold cold',
    'hot': 'hot hot hot',
    'big': 'big big big',
    'small': 'small small small',
    'long': 'long long long',
    'short': 'short short short',
    'loud': 'loud loud loud',
    'quiet': 'quiet quiet quiet',
}

PHRASE_MAP = [
    (r"fist bump", "fist my bump"),
    (r"i don'?t understand", "no understand"),
    (r"i do not understand", "no understand"),
    (r"i don'?t know", "I not know"),
    (r"what do you mean", "what mean"),
    (r"what does that mean", "what mean"),
    (r"what does .+ mean", "what mean"),
    (r"i need a word for", "need word."),
    (r"i'?m going to", "I"),
    (r"going to ", ""),
    (r"want to ", "want "),
    (r"need to ", "need "),
    (r"have to ", "must "),
    (r"try to ", "try "),
    (r"able to ", "can "),
    (r"in order to ", "to "),
    (r"because of ", "because "),
    (r"a lot of ", "many "),
    (r"lots of ", "many "),
    (r"kind of ", ""),
    (r"sort of ", ""),
    (r"right now", "now"),
    (r"at this point", "now"),
    (r"at the moment", "now"),
    (r"as well", "also"),
    (r"in addition", "also"),
    (r"however", "but"),
    (r"therefore", "so"),
    (r"nevertheless", "but"),
    (r"furthermore", "also"),
    (r"approximately", "about"),
    (r"regarding", "about"),
    (r"concerning", "about"),
    (r"it seems like", "maybe"),
    (r"it appears that", "maybe"),
    (r"i think that", "I think"),
    (r"i believe that", "I think"),
    (r"you know what", ""),
    (r"to be honest", ""),
    (r"basically", ""),
    (r"actually", ""),
    (r"literally", ""),
    (r"really", "very"),
    (r"extremely", "very very"),
    (r"incredibly", "very very"),
    (r"goodbye", "see you later. But I no see you later"),
]


# === PRE-TTS TEXT NORMALIZATION ===
# Implements the Pre-TTS Normalization Checklist so the voice never speaks
# "asterisk", "backtick", a raw file path, or a clipped abbreviation.
# Goal: the string handed to TTS is plain spoken words + basic punctuation.

_DIGIT_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven",
                "eight", "nine"]
_ONES = ["", "one", "two", "three", "four", "five", "six", "seven", "eight",
         "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
         "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
         "eighty", "ninety"]

_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF"
    "\U0000FE00-\U0000FE0F\U0001F1E6-\U0001F1FF\u200D]+",
    flags=re.UNICODE)

_UNIT_MAP = {
    "kb": "kilobytes", "mb": "megabytes", "gb": "gigabytes", "tb": "terabytes",
    "pb": "petabytes",
    "kib": "kibibytes", "mib": "mebibytes", "gib": "gibibytes", "tib": "tebibytes",
}


def _int_to_words(n):
    """Spell out a non-negative integer as English words."""
    n = int(n)
    if n == 0:
        return "zero"
    if n < 20:
        return _ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return _TENS[t] + ("-" + _ONES[o] if o else "")
    if n < 1000:
        h, r = divmod(n, 100)
        return _ONES[h] + " hundred" + (" " + _int_to_words(r) if r else "")
    if n < 1000000:
        th, r = divmod(n, 1000)
        return _int_to_words(th) + " thousand" + (" " + _int_to_words(r) if r else "")
    if n < 1000000000:
        m, r = divmod(n, 1000000)
        return _int_to_words(m) + " million" + (" " + _int_to_words(r) if r else "")
    b, r = divmod(n, 1000000000)
    return _int_to_words(b) + " billion" + (" " + _int_to_words(r) if r else "")


def _number_to_words(num):
    """Spell out an integer or decimal string ('12' -> 'twelve')."""
    num = num.strip()
    if num.startswith("-"):
        return "minus " + _number_to_words(num[1:])
    if "." in num:
        whole, frac = num.split(".", 1)
        whole_words = _int_to_words(int(whole)) if whole else "zero"
        frac_words = " ".join(_DIGIT_WORDS[int(d)] for d in frac if d.isdigit())
        return whole_words + " point " + frac_words if frac_words else whole_words
    return _int_to_words(int(num))


def _read_digits(num):
    """Read a number digit-by-digit (ports/IDs): 18436 -> one eight four three six."""
    return " ".join(_DIGIT_WORDS[int(d)] for d in num if d.isdigit())


def normalize_for_speech(text):
    """Clean raw text into plain spoken words for TTS.

    Checklist: strip markdown/symbols/emoji/paths/URLs, expand technical
    shorthand (12GB, tok/s, VRAM, ports) into speech-friendly words.
    Returns plain words with only commas, periods, question/exclamation marks.
    """
    if not text or not text.strip():
        return text
    s = " " + text + " "  # pad so \b patterns work at the edges

    # Fenced code blocks: drop, leave a spoken placeholder.
    s = re.sub(r"```.*?```", " code omitted. ", s, flags=re.DOTALL)
    s = re.sub(r"~~~.*?~~~", " code omitted. ", s, flags=re.DOTALL)

    # Inline code: keep the words, drop the backticks.
    s = re.sub(r"`([^`]*)`", r" \1 ", s)
    s = s.replace("`", " ")

    # Markdown links/images: keep link text, drop the URL.
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r" \1 ", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r" \1 ", s)
    s = re.sub(r"\[([^\]]*)\]", r" \1 ", s)

    # URLs and file paths: drop.
    s = re.sub(r"(?:https?://|www\.)\S+", " ", s)
    s = re.sub(r"\b[A-Za-z]:[\\/][^\s]*", " ", s)   # Windows paths C:\...
    s = re.sub(r"(?:/[\w.-]+){2,}", " ", s)          # unix paths /a/b/c
    s = re.sub(r"\.\./|\./", " ", s)                 # relative ./ ../

    # HTML tags and common entities.
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("&amp;", " and ").replace("&lt;", " ").replace("&gt;", " ")
    s = s.replace("&nbsp;", " ").replace("&quot;", '"').replace("&#39;", "'")
    s = s.replace("&", " and ")

    # Emoji and pictographs.
    s = _EMOJI_RE.sub(" ", s)

    # Arrows / math / currency / percent -> spoken words.
    s = re.sub(r"->|→|=>|>>", " to ", s)
    s = re.sub(r"<-", " from ", s)
    s = re.sub(r"\+", " plus ", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*%", r" \1 percent ", s)
    s = s.replace("%", " percent ")
    s = re.sub(r"\$(\d+(?:\.\d+)?)", r" \1 dollars ", s)

    # Number ranges and technical tokens that read choppy out loud:
    #   ranges   0-711 / 30–101  -> "0 to 711"   (no dash pause)
    #   GPU0 / GPU 1            -> "GPU zero"    (split the attached digit)
    #   --flag / --multi-word   -> drop leading dashes, split inner hyphens
    # Hyphen split is letter-letter only, so negatives and numeric ranges
    # (already handled above) are untouched.
    s = re.sub(r"(\d+)\s*[-–—]\s*(\d+)", r"\1 to \2", s)
    s = re.sub(r"\bGPU\s*(\d+)\b",
               lambda m: "GPU " + _number_to_words(m.group(1)), s,
               flags=re.IGNORECASE)
    s = re.sub(r"--+(?=[A-Za-z])", " ", s)
    s = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", s)

    # Technical shorthand expansion.
    s = re.sub(r"\bVRAM\b|\bvram\b", "vee ram", s)
    s = re.sub(r"\b(?:tok|token|tokens)/s\b|\b(?:tok|token|tokens) per second\b",
               "tokens per second", s, flags=re.IGNORECASE)

    # Sizes: 12GB, 64 GB, 1.5TiB -> words.
    def _size_repl(m):
        num = str(m.group(1))
        unit = str(m.group(2)).lower()
        words = _number_to_words(num)
        base = _UNIT_MAP.get(unit)
        if base is None:
            base = unit + "s"
        try:
            if float(num) == 1.0 and base.endswith("s"):
                base = base[:-1]
        except ValueError:
            pass
        return " " + words + " " + base + " "
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s*(kb|mb|gb|tb|pb|kib|mib|gib|tib)\b",
               _size_repl, s, flags=re.IGNORECASE)

    # Ports/IDs: read digit-by-digit so they sound natural.
    def _port_repl(m):
        return " port " + _read_digits(m.group(1)) + " "
    s = re.sub(r"\bport\s+(?:number\s+)?(\d{2,6})\b", _port_repl, s,
               flags=re.IGNORECASE)

    # Clock times: 12:30 -> twelve thirty (before generic number expansion).
    s = re.sub(r"\b(\d{1,2}):(\d{2})\b",
               lambda m: _number_to_words(m.group(1)) + " " + _number_to_words(m.group(2)),
               s)

    # Decimals, even when a unit letter follows (3.5s, 2.4GHz):
    s = re.sub(r"(?<![\d.])\d+\.\d+(?!\d)",
               lambda m: " " + _number_to_words(m.group(0)) + " ", s)
    # Standalone integers; trailing \b keeps ordinals (5th) for TTS to read:
    s = re.sub(r"\b\d+\b", lambda m: " " + _number_to_words(m.group(0)) + " ", s)

    # Strip leftover symbols TTS would read aloud or that look wrong.
    s = re.sub(r"[*#|~^<>{}\[\]()]", " ", s)
    s = s.replace("_", " ")
    s = re.sub(r"[—–]", " ", s)          # em/en dashes
    s = re.sub(r"…", " ", s)             # ellipsis
    s = re.sub(r"[“”]", '"', s)          # curly double quotes
    s = re.sub(r"[‘’]", "'", s)          # curly apostrophes
    s = re.sub(r"\s*:\s*", ", ", s)      # colon -> comma pause
    s = re.sub(r"\s*;\s*", ", ", s)      # semicolon -> comma pause

    # Latin abbreviations -> spoken forms.
    s = re.sub(r"\be\.g\.", "for example", s, flags=re.IGNORECASE)
    s = re.sub(r"\bi\.e\.", "that is", flags=re.IGNORECASE, string=s)
    s = re.sub(r"\bvs\.", "versus", s, flags=re.IGNORECASE)

    # Collapse whitespace and tidy punctuation spacing.
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([.,!?])", r"\1", s)
    s = re.sub(r",{2,}", ",", s)
    s = re.sub(r"\.{2,}", ".", s)
    s = re.sub(r"\bpercent\s+percent\b", "percent", s)

    s = s.strip()
    if s and s[0].islower():
        s = s[0].upper() + s[1:]
    return s


def rocky_transform(text):
    """Transform English text into Rocky's speech patterns.

    Runs the pre-TTS normalization checklist first (strip markdown/symbols/emoji,
    expand technical shorthand into spoken words), then applies Rocky's clipped,
    earnest delivery. This is the single text->speech entry for both rocky_say
    and rocky_cli, so every spoken line is cleaned before it reaches TTS.
    """
    if not text or not text.strip():
        return text

    text = normalize_for_speech(text)
    if not text or not text.strip():
        return text

    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    result = []
    stmt_counter = 0  # for occasional "Statement." tags (MK-3: subtle, not scripted)

    for sentence in sentences:
        s = sentence.strip()
        if not s:
            continue

        is_question = s.endswith('?')

        for pattern, replacement in PHRASE_MAP:
            s = re.sub(pattern, replacement, s, flags=re.IGNORECASE)

        words = s.split()
        # Triple-emphasis ("fixed fixed fixed") only for very short exclamations
        # (1-2 words). Inside a full sentence XTTS pauses between each repeat and
        # the delivery turns choppy, so normal prose keeps the word single.
        allow_emphasis = len(words) <= 2
        new_words = []
        for w in words:
            lower = w.lower().rstrip('.,!?;:')
            punct = w[len(lower):] if len(w) > len(lower) else ''

            if lower in CONTRACTIONS:
                new_words.append(CONTRACTIONS[lower] + punct)
            elif lower in EMPHASIS_MAP and allow_emphasis:
                new_words.append(EMPHASIS_MAP[lower] + punct)
            elif lower in ARTICLES:
                continue
            elif lower in AUXILIARIES and len(new_words) > 0:
                continue
            else:
                new_words.append(w)

        s = ' '.join(new_words)
        s = re.sub(r'\s+', ' ', s).strip()

        if is_question and 'question' not in s.lower():
            s = s.rstrip('?').strip() + ', question?'
        elif is_question:
            s = s.rstrip('?').strip() + '?'
        elif s.endswith('.') and not s.lower().endswith(('statement', 'sarcasm')):
            # Occasional dry-statement tag: only short declarative sentences,
            # every third one, so it stays a habit rather than a script.
            word_count = len([w for w in s.split() if w not in ('.', ',')])
            stmt_counter += 1
            if 2 <= word_count <= 6 and stmt_counter % 3 == 0:
                s = s.rstrip('.') + '. Statement.'

        if s:
            s = s[0].upper() + s[1:]

        result.append(s)

    output = ' '.join(result)
    output = re.sub(r'\s+', ' ', output)
    output = re.sub(r'\s+([.,!?])', r'\1', output)
    output = re.sub(r'\.\.+', '.', output)

    return output.strip()


# === SERVER MANAGEMENT ===

def server_start():
    # An explicit start clears any manual-stop marker (the supervisor honors
    # that marker by not restarting rocky on its own).
    try:
        os.unlink(MANUAL_STOP_MARKER)
    except FileNotFoundError:
        pass
    import urllib.request
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{SERVER_PORT}/health", timeout=2)
        print("Server already running.", file=sys.stderr)
        return
    except Exception:
        pass

    print("Starting Rocky TTS server (model load takes ~17s)...", file=sys.stderr)

    # coqui-tts may prompt for TOS agreement on model load; pre-agree so the
    # detached server never blocks on it.
    os.environ["COQUI_TOS_AGREED"] = "1"

    ref_escaped = REFERENCE.replace("\\", "/")
    server_script = f'''
import os, sys, tempfile, time, json
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["OMP_NUM_THREADS"] = "1"
from http.server import HTTPServer, BaseHTTPRequestHandler
REFERENCE = r"{REFERENCE}"
print("Loading XTTS v2...", flush=True)
from TTS.api import TTS
import torch
t0 = time.time()
tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
if torch.cuda.is_available():
    tts = tts.to("cuda")
    print("Using CUDA", flush=True)
print(f"Ready in {{time.time()-t0:.0f}}s on port {SERVER_PORT}", flush=True)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length",0))).decode()
        try: text = json.loads(body).get("text","")
        except: text = body
        if not text.strip():
            self.send_response(400); self.end_headers(); return
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f: tmp = f.name
        tts.tts_to_file(text=text, speaker_wav=REFERENCE, language="en", file_path=tmp)
        with open(tmp,"rb") as f: wav = f.read()
        os.unlink(tmp)
        self.send_response(200)
        self.send_header("Content-Type","audio/wav")
        self.end_headers()
        self.wfile.write(wav)
    def do_GET(self):
        if self.path == "/health":
            self.send_response(200); self.send_header("Content-Type","application/json"); self.end_headers()
            self.wfile.write(b\'{{"status":"ok","voice":"rocky"}}\')
        else: self.send_response(404); self.end_headers()

HTTPServer(("127.0.0.1",{SERVER_PORT}), H).serve_forever()
'''
    # The rocky venv has no coqui-tts; prefer tts-env-311 (has it + cached xtts_v2)
    _tts_python = r"C:\Users\sidur\tts-env-311\Scripts\python.exe"
    python = _tts_python if os.path.exists(_tts_python) else _venv_python()
    log_path = os.path.join(LOGS_DIR, "rocky_server.log")

    kwargs = {}
    if IS_WINDOWS:
        # Windows: use DETACHED_PROCESS + CREATE_NEW_PROCESS_GROUP
        import ctypes
        DETACHED_PROCESS = 0x00000008
        CREATE_NEW_PROCESS_GROUP = 0x00000200
        kwargs["creationflags"] = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True

    proc = subprocess.Popen(
        [python, "-c", server_script],
        stdout=open(log_path, "w"),
        stderr=subprocess.STDOUT,
        **kwargs,
    )
    with open(SERVER_PID, "w") as f:
        f.write(str(proc.pid))

    import urllib.request, time
    for _ in range(60):
        time.sleep(1)
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{SERVER_PORT}/health", timeout=2)
            print("Server ready.", file=sys.stderr)
            return
        except Exception:
            pass
    print(f"Server failed to start. Check {log_path}", file=sys.stderr)


def server_stop():
    """Stop the XTTS server and anything still holding its port.

    Kills the recorded pid's process tree, then any process still LISTENING
    on the port (the recorded pid can be a launcher shim whose real listener
    is a child process — killing only the shim orphans the listener).
    Writes a manual-stop marker so rocky_supervisor.py leaves rocky off.
    """
    import time
    killed = set()
    if os.path.exists(SERVER_PID):
        try:
            killed.add(int(open(SERVER_PID).read().strip()))
        except ValueError:
            pass
        os.unlink(SERVER_PID)
    for pid in _port_owner_pids(SERVER_PORT):
        killed.add(pid)
    for pid in sorted(killed):
        _kill_process_tree(pid)
    with open(MANUAL_STOP_MARKER, "w") as f:
        f.write(str(int(time.time())))
    if killed:
        print(f"Rocky XTTS server stopped (killed PIDs: {', '.join(map(str, sorted(killed)))}).",
              file=sys.stderr)
    else:
        print("No server running. Start with: python rocky_say.py --server start",
              file=sys.stderr)


def server_status():
    import urllib.request
    try:
        resp = urllib.request.urlopen(f"http://127.0.0.1:{SERVER_PORT}/health", timeout=2)
        print(f"Server running on port {SERVER_PORT}")
        print(resp.read().decode())
    except Exception:
        print("Server not running. Start with: python rocky_say.py --server start")


# === RVC CONVERSION SERVER ===
# A cold RVC subprocess costs ~6.5s of fixed overhead (torch import + model
# load) regardless of audio length. A resident server loads VC once and serves
# conversions in ~1-2s. Defaults to GPU 1 (RTX 3060) because GPU 0 hosts the
# XTTS server and has little headroom.

RVC_SERVER_PORT = 59721
RVC_SERVER_PID  = os.path.join(LOGS_DIR, "rocky_rvc_server.pid")


def rvc_server_start(device="1"):
    import urllib.request
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{RVC_SERVER_PORT}/health", timeout=2)
        print("RVC server already running.", file=sys.stderr)
        return
    except Exception:
        pass

    if not os.path.exists(RVC_MODEL):
        print(f"Error: RVC model not found at {RVC_MODEL}", file=sys.stderr)
        return

    server_script = f'''
import os, sys, io, json, tempfile, traceback
os.environ["weight_root"] = r"{ASSETS_DIR}"
os.environ["index_root"] = r"{ASSETS_DIR}"
os.environ["rmvpe_root"] = r"{ASSETS_DIR}"
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
from http.server import HTTPServer, BaseHTTPRequestHandler

# Load the VC model ONCE at startup
from infer.modules.vc.modules import VC
from configs.config import Config
config = Config()
vc = VC(config)
vc.get_vc("rocky_voice.pth")
print("RVC model loaded.", flush=True)

import soundfile as sf
import numpy as np

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/health":
            body = json.dumps({{"status": "ok", "voice": "rocky-rvc"}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            wav_in = self.rfile.read(n)
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                f.write(wav_in)
                src = f.name
            info, opt = vc.vc_single(0, src, 0, None, "rmvpe", "", "", 0.75, 3, 0, 0.25, 0.33)
            os.unlink(src)
            audio = opt[1]
            if audio.ndim == 1:
                audio = audio.reshape(-1, 1)
            buf = io.BytesIO()
            sf.write(buf, audio, opt[0], format="WAV")
            body = buf.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            traceback.print_exc()
            self.send_response(500)
            self.end_headers()

print(f"RVC server listening on 127.0.0.1:{RVC_SERVER_PORT}", flush=True)
HTTPServer(("127.0.0.1", {RVC_SERVER_PORT}), H).serve_forever()
'''
    python = _venv_python()
    log_path = os.path.join(LOGS_DIR, "rocky_rvc_server.log")

    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env["PYTHONPATH"] = RVC_DIR
    env["CUDA_VISIBLE_DEVICES"] = device
    env["weight_root"] = ASSETS_DIR
    env["index_root"] = ASSETS_DIR
    env["rmvpe_root"] = ASSETS_DIR

    kwargs = {}
    if IS_WINDOWS:
        DETACHED_PROCESS = 0x00000008
        CREATE_NEW_PROCESS_GROUP = 0x00000200
        kwargs["creationflags"] = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True

    proc = subprocess.Popen(
        [python, "-c", server_script],
        stdout=open(log_path, "w"),
        stderr=subprocess.STDOUT,
        cwd=RVC_DIR,
        env=env,
        **kwargs,
    )
    with open(RVC_SERVER_PID, "w") as f:
        f.write(str(proc.pid))

    import time
    for _ in range(90):
        time.sleep(1)
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{RVC_SERVER_PORT}/health", timeout=2)
            print("RVC server ready.", file=sys.stderr)
            return
        except Exception:
            pass
    print(f"RVC server failed to start. Check {log_path}", file=sys.stderr)


def rvc_server_stop():
    killed = set()
    if os.path.exists(RVC_SERVER_PID):
        try:
            killed.add(int(open(RVC_SERVER_PID).read().strip()))
        except ValueError:
            pass
        os.unlink(RVC_SERVER_PID)
    for pid in _port_owner_pids(RVC_SERVER_PORT):
        killed.add(pid)
    for pid in sorted(killed):
        _kill_process_tree(pid)
    if killed:
        print(f"RVC server stopped (killed PIDs: {', '.join(map(str, sorted(killed)))}).",
              file=sys.stderr)
    else:
        print("No RVC server running.", file=sys.stderr)


def rvc_server_status():
    import urllib.request
    try:
        resp = urllib.request.urlopen(f"http://127.0.0.1:{RVC_SERVER_PORT}/health", timeout=2)
        print(f"RVC server running on port {RVC_SERVER_PORT}")
        print(resp.read().decode())
    except Exception:
        print("RVC server not running. Start with: python rocky_say.py --rvc-server start")


def rvc_convert_via_server(wav_data):
    """Fast path: POST raw WAV bytes to the resident RVC server. None if down."""
    import urllib.request
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{RVC_SERVER_PORT}/",
            data=wav_data,
            headers={"Content-Type": "audio/wav"},
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            return resp.read()
    except Exception:
        return None


# === TTS GENERATION ===

def generate_via_server(text):
    """Try the persistent XTTS server (fast path ~3s)."""
    import urllib.request
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{SERVER_PORT}/health", timeout=1)
    except Exception:
        return None

    payload = json.dumps({"text": text}).encode()
    req = urllib.request.Request(
        f"http://127.0.0.1:{SERVER_PORT}",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        resp = urllib.request.urlopen(req, timeout=120)
        return resp.read()
    except Exception:
        return None


def generate_standalone(text):
    """Standalone XTTS v2 generation (slow path ~22s cold start)."""
    python = _tts_python()

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        tmp = f.name

    escaped_text = text.replace('"', '\\"').replace("\\", "\\\\")
    ref_escaped = REFERENCE.replace("\\", "\\\\")
    script = f'''
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["OMP_NUM_THREADS"] = "1"
from TTS.api import TTS
tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
tts.tts_to_file(text="""{escaped_text}""", speaker_wav=r"{REFERENCE}", language="en", file_path=r"{tmp}")
'''
    subprocess.run([python, "-c", script], capture_output=True)
    if os.path.exists(tmp) and os.path.getsize(tmp) > 0:
        with open(tmp, "rb") as f:
            wav = f.read()
        os.unlink(tmp)
        return wav
    return None


def generate_yourtts(text):
    """Generate with YourTTS zero-shot voice cloning (recommended)."""
    python = _tts_python()

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        tmp = f.name

    escaped_text = text.replace('"', '\\"').replace("\\", "\\\\")
    script = f'''
import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["OMP_NUM_THREADS"] = "1"
from TTS.api import TTS
tts = TTS("tts_models/multilingual/multi-dataset/your_tts")
tts.tts_to_file(text="""{escaped_text}""", speaker_wav=r"{REFERENCE}", language="en", file_path=r"{tmp}")
'''
    subprocess.run([python, "-c", script], capture_output=True)
    if os.path.exists(tmp) and os.path.getsize(tmp) > 0:
        with open(tmp, "rb") as f:
            wav = f.read()
        os.unlink(tmp)
        return wav
    return None


def generate_rvc(text):
    """XTTS v2 + RVC v2 voice conversion."""
    wav = generate_via_server(text) or generate_standalone(text)
    if not wav:
        print("Error: XTTS generation failed (needed as RVC input)", file=sys.stderr)
        return None
    return rvc_convert(wav)


def rvc_convert(wav_data):
    """RVC v2 voice conversion on an existing WAV (bytes in, bytes out or None)."""
    if not os.path.exists(RVC_MODEL):
        print(f"Error: RVC model not found at {RVC_MODEL}", file=sys.stderr)
        return None

    # Fast path: resident RVC server (skips ~6.5s of cold subprocess overhead)
    converted = rvc_convert_via_server(wav_data)
    if converted:
        return converted

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(wav_data)
        xtts_tmp = f.name

    python = _venv_python()

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        rvc_tmp = f.name

    rvc_script = f'''
import sys, os
os.environ["weight_root"] = r"{ASSETS_DIR}"
os.environ["index_root"] = r"{ASSETS_DIR}"
os.environ["rmvpe_root"] = r"{ASSETS_DIR}"
from infer.modules.vc.modules import VC
from configs.config import Config
config = Config()
vc = VC(config)
vc.get_vc("rocky_voice.pth")
info, opt = vc.vc_single(0, r"{xtts_tmp}", 0, None, "rmvpe", "", "", 0.75, 3, 0, 0.25, 0.33)
import soundfile as sf
audio = opt[1]
if audio.ndim == 1:
    audio = audio.reshape(-1, 1)
sf.write(r"{rvc_tmp}", audio, opt[0])
'''
    # Build a clean subprocess env: never inherit the caller's PYTHONPATH
    # (Hermes shell injection breaks numba/librosa ABI in the RVC worker).
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env["PYTHONPATH"] = RVC_DIR
    result = subprocess.run(
        [python, "-c", rvc_script], capture_output=True, cwd=RVC_DIR, env=env
    )
    os.unlink(xtts_tmp)

    if os.path.exists(rvc_tmp) and os.path.getsize(rvc_tmp) > 0:
        with open(rvc_tmp, "rb") as f:
            wav = f.read()
        os.unlink(rvc_tmp)
        return wav

    stderr = result.stderr.decode() if result.stderr else ""
    print("Error: RVC conversion failed", file=sys.stderr)
    for line in stderr.split('\n'):
        if any(k in line for k in ('Error', 'error', 'Traceback')):
            print(f"  {line}", file=sys.stderr)
    return None


def apply_speed(wav_data, speed):
    """Apply speed adjustment via ffmpeg atempo filter."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(wav_data)
        in_path = f.name
    out_path = in_path + ".speed.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", in_path, "-filter:a", f"atempo={speed}", out_path],
        capture_output=True,
    )
    os.unlink(in_path)
    if os.path.exists(out_path):
        with open(out_path, "rb") as f:
            result = f.read()
        os.unlink(out_path)
        return result
    return wav_data


def play_audio(wav_data):
    """Play WAV audio (cross-platform)."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(wav_data)
        path = f.name
    try:
        if IS_WINDOWS:
            # Use Windows Media Player via PowerShell (no extra deps needed)
            subprocess.run(
                ["powershell", "-c",
                 f"(New-Object Media.SoundPlayer '{path}').PlaySync()"],
                check=True,
            )
        elif IS_MAC:
            subprocess.run(["afplay", path])
        else:
            subprocess.run(["aplay", path])
    finally:
        try:
            os.unlink(path)
        except Exception:
            pass


# === MAIN ===

def main():
    parser = argparse.ArgumentParser(
        prog="rocky_say",
        description="Rocky voice TTS — Project Hail Mary",
        epilog="Tip: --server start  loads the model once for ~3s/call instead of ~22s",
    )
    parser.add_argument("text", nargs="?", help="Text to speak")
    parser.add_argument("-s", "--speed", type=float, default=1.5,
                        help="Playback speed (default: 1.5, range: 0.5-2.0)")
    parser.add_argument("-m", "--model", choices=["yourtts", "xtts", "rvc"], default="xtts",
                        help="Voice model: xtts (default, server-backed), yourtts, rvc")
    parser.add_argument("-f", "--file", help="Read text from file")
    parser.add_argument("-o", "--output", help="Save WAV to file instead of playing")
    parser.add_argument("--raw", action="store_true",
                        help="Skip Rocky text transform, speak text as-is")
    parser.add_argument("--transform-only", action="store_true",
                        help="Only show Rocky-speak transformation, no audio")
    parser.add_argument("--server", choices=["start", "stop", "status"],
                        help="Manage persistent TTS server (for faster xtts generation)")
    parser.add_argument("--rvc-server", choices=["start", "stop", "status"], nargs="?",
                        const="start", default=None, metavar="CMD",
                        help="Manage resident RVC conversion server (port 59721, ~1-2s/call)")

    args = parser.parse_args()

    if args.rvc_server:
        {"start": rvc_server_start, "stop": rvc_server_stop,
         "status": rvc_server_status}[args.rvc_server]()
        return

    if args.server:
        {"start": server_start, "stop": server_stop, "status": server_status}[args.server]()
        return

    # Get input text
    text = args.text
    if args.file:
        with open(args.file) as f:
            text = f.read()
    if not text and not sys.stdin.isatty():
        text = sys.stdin.read()
    if not text:
        parser.print_help()
        sys.exit(1)

    text = text.strip()

    if not args.raw:
        original = text
        text = rocky_transform(text)
        if text != original:
            print(f"Rocky: {text}", file=sys.stderr)

    if args.transform_only:
        print(text)
        return

    if not os.path.exists(REFERENCE):
        print(f"Error: Voice reference not found at {REFERENCE}", file=sys.stderr)
        sys.exit(1)

    # Generate audio
    if args.model == "yourtts":
        wav = generate_yourtts(text)
    elif args.model == "rvc":
        wav = generate_rvc(text)
    else:  # xtts
        wav = generate_via_server(text) or generate_standalone(text)

    if not wav:
        print("Error: TTS generation failed", file=sys.stderr)
        sys.exit(1)

    if args.speed != 1.0:
        wav = apply_speed(wav, args.speed)

    if args.output:
        with open(args.output, "wb") as f:
            f.write(wav)
        print(args.output)
    else:
        play_audio(wav)


if __name__ == "__main__":
    main()
