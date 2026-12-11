#!/usr/bin/env python
"""Multimodal vision probe for the model bake-off (C:/models/bakeoff).

Generates deterministic test images with known ground truth (pure-stdlib PNG
encoder — NO third-party deps, immune to venv/PYTHONPATH contamination),
queries an OpenAI-compatible /v1/chat/completions endpoint (image_url
content), scores the answers, and writes CSV + JSON evidence.

Usage (any Python 3.8+):
    python vision_probe.py --port 8080 --label qwen4-prod
    python vision_probe.py --port 8091 --label atomicchat-ad-iq2m --reps 1

Exit codes: 0 = ran (even with per-image failures), 2 = endpoint unreachable.
"""
import argparse
import base64
import csv
import json
import math
import re
import struct
import sys
import time
import urllib.request
import zlib
from datetime import datetime, timezone
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
IMG_DIR = BENCH_DIR / "test_images"
RESULTS_DIR = BENCH_DIR / "results"
SIZE = 512

# ------------------------------------------------------- minimal PNG writer

def write_png(path, width, height, pixels):
    """pixels: bytearray of width*height*3 RGB."""
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)  # filter type 0 (None)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8-bit RGB
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
    Path(path).write_bytes(png)

# ------------------------------------------------------- shape rasterizing

def _blank():
    return bytearray(SIZE * SIZE * 3)

def _set_px(px, x, y, color):
    if 0 <= x < SIZE and 0 <= y < SIZE:
        i = (y * SIZE + x) * 3
        px[i:i + 3] = bytes(color)

def _fill_circle(px, cx, cy, r, color):
    r2 = r * r
    y0, y1 = max(0, cy - r), min(SIZE - 1, cy + r)
    for y in range(y0, y1 + 1):
        dy = y - cy
        span = int(math.sqrt(max(0.0, r2 - dy * dy)))
        for x in range(max(0, cx - span), min(SIZE - 1, cx + span) + 1):
            _set_px(px, x, y, color)

def _fill_square(px, cx, cy, half, color):
    for y in range(max(0, cy - half), min(SIZE, cy + half + 1)):
        for x in range(max(0, cx - half), min(SIZE, cx + half + 1)):
            _set_px(px, x, y, color)

def _in_poly(x, y, pts):
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside

def _fill_poly(px, pts, color):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    for y in range(max(0, int(min(ys))), min(SIZE, int(max(ys)) + 1)):
        for x in range(max(0, int(min(xs))), min(SIZE, int(max(xs)) + 1)):
            if _in_poly(x + 0.5, y + 0.5, pts):
                _set_px(px, x, y, color)

def _star_pts(cx, cy, r):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rad = r if i % 2 == 0 else r * 0.382
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    return pts

def _tri_pts(cx, cy, r):
    pts = []
    for i in range(3):
        ang = -math.pi / 2 + i * 2 * math.pi / 3
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts

# ------------------------------------------------------- test cases

def build_test_images():
    """Return [(name, question, expected, scorer)] and write PNGs to IMG_DIR."""
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    cases = []

    # 1. three red circles
    px = _blank()
    for cx, cy in ((128, 160), (384, 160), (256, 384)):
        _fill_circle(px, cx, cy, 70, (220, 30, 30))
    write_png(IMG_DIR / "three_red_circles.png", SIZE, SIZE, px)
    cases.append(("three_red_circles.png",
                  "How many red circles are in this image? Reply with only the number.",
                  3, "int"))

    # 2. one blue square
    px = _blank()
    _fill_square(px, 256, 256, 140, (30, 80, 220))
    write_png(IMG_DIR / "blue_square.png", SIZE, SIZE, px)
    cases.append(("blue_square.png",
                  "What color is the large shape in the middle of this image? "
                  "Reply with only the color name.",
                  "blue", "contains"))

    # 3. five yellow stars
    px = _blank()
    for cx, cy in ((110, 120), (400, 120), (256, 256), (110, 400), (400, 400)):
        _fill_poly(px, _star_pts(cx, cy, 62), (250, 200, 20))
    write_png(IMG_DIR / "five_yellow_stars.png", SIZE, SIZE, px)
    cases.append(("five_yellow_stars.png",
                  "How many yellow stars are in this image? Reply with only the number.",
                  5, "int"))

    # 4. two green triangles
    px = _blank()
    _fill_poly(px, _tri_pts(150, 256, 100), (20, 160, 60))
    _fill_poly(px, _tri_pts(380, 256, 100), (20, 160, 60))
    write_png(IMG_DIR / "two_green_triangles.png", SIZE, SIZE, px)
    cases.append(("two_green_triangles.png",
                  "How many green triangles are in this image? Reply with only the number.",
                  2, "int"))
    return cases

# ------------------------------------------------------- scoring

def score(answer, expected, kind):
    a = (answer or "").strip().lower()
    if kind == "int":
        m = re.search(r"-?\d+", a)
        return bool(m) and int(m.group()) == int(expected)
    return str(expected).lower() in a

# ------------------------------------------------------- HTTP

def http_json(url, payload, timeout):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def get_health(base, timeout=10):
    with urllib.request.urlopen(base + "/health", timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def chat_once(base, img_b64, question, max_tokens, timeout):
    payload = {
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": question},
                {"type": "image_url",
                 "image_url": {"url": "data:image/png;base64," + img_b64}},
            ],
        }],
        "max_tokens": max_tokens,
        "temperature": 0,
        "stream": False,
    }
    data = http_json(base + "/v1/chat/completions", payload, timeout)
    return data["choices"][0]["message"].get("content") or ""

# ------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="Multimodal vision probe")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--label", required=True)
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--max-tokens", type=int, default=512,
                    help="reasoning models spend tokens before answering; 512 covers ~90 reasoning + answer")
    ap.add_argument("--base-url", default=None,
                    help="override http://127.0.0.1:<port>")
    args = ap.parse_args()

    base = (args.base_url or f"http://127.0.0.1:{args.port}").rstrip("/")
    try:
        health = get_health(base)
    except Exception as e:
        print(f"ERROR: endpoint {base} unreachable: {e}", file=sys.stderr)
        sys.exit(2)
    model = health.get("model", "?")
    if not health.get("images", False):
        print(f"WARNING: {base} reports images=false - vision may fail.")

    t_img = time.time()
    cases = build_test_images()
    print(f"Generated {len(cases)} test images in {time.time() - t_img:.1f}s")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    rows = []
    for rep in range(1, args.reps + 1):
        for name, question, expected, kind in cases:
            b64 = base64.b64encode((IMG_DIR / name).read_bytes()).decode()
            t0 = time.time()
            err = ""
            answer = ""
            try:
                answer = chat_once(base, b64, question, args.max_tokens, args.timeout)
            except Exception as e:
                err = type(e).__name__ + ": " + str(e)[:200]
            secs = round(time.time() - t0, 2)
            ok = (not err) and score(answer, expected, kind)
            rows.append({
                "label": args.label, "rep": rep, "image": name,
                "question": question, "expected": expected,
                "answer": answer.replace("\n", " ")[:200],
                "pass": int(ok), "error": err, "secs": secs,
            })
            print(f"[{args.label}] rep{rep} {name}: {'PASS' if ok else 'FAIL'} "
                  f"({secs}s) answer={answer[:60]!r}" + (f" err={err}" if err else ""))

    csv_path = RESULTS_DIR / f"vision_{args.label}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    passed = sum(r["pass"] for r in rows)
    secs_sorted = sorted(r["secs"] for r in rows)
    summary = {
        "label": args.label, "model": model, "base_url": base,
        "started_local": stamp, "reps": args.reps,
        "total": len(rows), "passed": passed,
        "pass_pct": round(100.0 * passed / len(rows), 1),
        "median_secs": secs_sorted[len(secs_sorted) // 2],
        "csv": str(csv_path),
    }
    json_path = RESULTS_DIR / f"vision_{args.label}.json"
    json_path.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"\nSUMMARY {args.label}: {passed}/{len(rows)} passed "
          f"({summary['pass_pct']}%) median {summary['median_secs']}s")
    print(f"CSV  : {csv_path}")
    print(f"JSON : {json_path}")
    return 0

if __name__ == "__main__":
    sys.exit(main())