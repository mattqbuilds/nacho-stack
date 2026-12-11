#!/usr/bin/env python
"""Text probe for the model bake-off (C:/models/bakeoff).

Fixed deterministic Q&A set with ground-truth scoring against an
OpenAI-compatible /v1/chat/completions endpoint. Handles reasoning models
(content may be empty if max_tokens is exhausted by reasoning_content).
Pure stdlib — no third-party deps.

Usage:
    python text_probe.py --port 8080 --label qwen4-prod
    python text_probe.py --port 8091 --label atomicchat-ad-iq2m --reps 1

Exit codes: 0 = ran, 2 = endpoint unreachable.
"""
import argparse
import csv
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BENCH_DIR / "results"

# (id, question, expected, scorer)
TASKS = [
    ("math_mult",
     "What is 17 * 23? Reply with only the number.",
     "391", "int"),
    ("capital_france",
     "What is the capital of France? Reply with only the city name.",
     "paris", "contains"),
    ("syllogism",
     "All bloops are razzies. All razzies are lazzies. Are all bloops lazzies? "
     "Answer with only yes or no.",
     "yes", "yesno"),
    ("exact_word",
     "Repeat exactly this word and nothing else: BANANA",
     "banana", "exact"),
    ("letter_count",
     "How many letters are in the word 'orange'? Reply with only the number.",
     "6", "int"),
    ("apple_reasoning",
     "I have 3 apples. I buy 5 more apples. I eat 2 apples. "
     "How many apples do I have now? Reply with only the number.",
     "6", "int"),
    ("python_builtin",
     "What Python built-in function converts a string of digits to an integer? "
     "Reply with only the function name.",
     "int", "word"),
    ("capital_japan",
     "What is the capital of Japan? Reply with only the city name.",
     "tokyo", "contains"),
]

# ------------------------------------------------------- scoring

def score(answer, expected, kind):
    a = (answer or "").strip()
    al = a.lower()
    if kind == "int":
        m = re.search(r"-?\d+", al)
        return bool(m) and int(m.group()) == int(expected)
    if kind == "contains":
        return expected.lower() in al
    if kind == "exact":
        return al.strip(".") == expected.lower()
    if kind == "word":
        return bool(re.search(r"\b" + re.escape(expected.lower()) + r"\b", al))
    if kind == "yesno":
        m = re.search(r"\b(yes|no)\b", al)
        return bool(m) and m.group(1) == expected.lower()
    return False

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

def chat_once(base, question, max_tokens, timeout):
    payload = {
        "messages": [{"role": "user", "content": question}],
        "max_tokens": max_tokens,
        "temperature": 0,
        "stream": False,
    }
    data = http_json(base + "/v1/chat/completions", payload, timeout)
    choice = data["choices"][0]
    msg = choice["message"]
    content = msg.get("content") or ""
    if not content.strip() and choice.get("finish_reason") == "length":
        # reasoning model exhausted the budget before answering
        return "", "truncated_by_max_tokens"
    return content, ""

# ------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="Text probe")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--label", required=True)
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--base-url", default=None)
    args = ap.parse_args()

    base = (args.base_url or f"http://127.0.0.1:{args.port}").rstrip("/")
    try:
        health = get_health(base)
    except Exception as e:
        print(f"ERROR: endpoint {base} unreachable: {e}", file=sys.stderr)
        sys.exit(2)
    model = health.get("model", "?")

    t_gen = time.time()
    print(f"Target: {base} model={model}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    rows = []
    for rep in range(1, args.reps + 1):
        for tid, question, expected, kind in TASKS:
            t0 = time.time()
            err = ""
            answer = ""
            try:
                answer, err = chat_once(base, question, args.max_tokens, args.timeout)
            except Exception as e:
                err = type(e).__name__ + ": " + str(e)[:200]
            secs = round(time.time() - t0, 2)
            ok = (not err) and score(answer, expected, kind)
            rows.append({
                "label": args.label, "rep": rep, "task": tid,
                "expected": expected,
                "answer": answer.replace("\n", " ")[:200],
                "pass": int(ok), "error": err, "secs": secs,
            })
            print(f"[{args.label}] rep{rep} {tid}: {'PASS' if ok else 'FAIL'} "
                  f"({secs}s) answer={answer[:60]!r}" + (f" err={err}" if err else ""))

    csv_path = RESULTS_DIR / f"text_{args.label}.csv"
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
    json_path = RESULTS_DIR / f"text_{args.label}.json"
    json_path.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"\nSUMMARY {args.label}: {passed}/{len(rows)} passed "
          f"({summary['pass_pct']}%) median {summary['median_secs']}s")
    print(f"CSV  : {csv_path}")
    print(f"JSON : {json_path}")
    return 0

if __name__ == "__main__":
    sys.exit(main())