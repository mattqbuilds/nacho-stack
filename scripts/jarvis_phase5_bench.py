#!/usr/bin/env python3
"""
jarvis_phase5_bench.py — single-request benchmark harness for the local Jarvis stack.

Safety:
- Does not default to a production endpoint/model. --base-url and --model are required.
- --dry-run performs no inference traffic; it only tokenizes/prints the payload.
- Actual sends require --confirm-traffic, so an accidental run cannot hit a live service.
- Appends one JSON object per request to --output (JSONL). It never modifies server config.

Usage examples:
  # dry run (no traffic)
  python3 scripts/jarvis_phase5_bench.py --base-url http://127.0.0.1:8082/v1 \
    --model /models/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf \
    --prompt-file /tmp/prompt.txt --max-tokens 256 --dry-run

  # actual request (explicit traffic confirmation)
  python3 scripts/jarvis_phase5_bench.py --base-url http://127.0.0.1:8082/v1 \
    --model /models/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf \
    --prompt-file /tmp/prompt.txt --max-tokens 256 --rep 1 \
    --output /tmp/bench.jsonl --confirm-traffic

This is a harness, not a benchmark campaign. Use BENCHMARK_MATRIX.md for the
matrix, reps, cold/warm rules, task suite, and decision gates.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def post_json(base: str, path: str, payload: dict, timeout: float) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        base.rstrip("/") + path,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {exc.code} from {path}: {detail[:2000]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"connection error from {base}{path}: {exc}") from exc


def root_base(base: str) -> str:
    return base.rstrip("/").removesuffix("/v1")


def api_base(base: str) -> str:
    return root_base(base) + "/v1"


def get_slots(base: str, timeout: float) -> dict | list:
    try:
        req = urllib.request.Request(root_base(base).rstrip("/") + "/slots", method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return json.loads(body) if body else []
    except Exception as exc:
        return {"error": str(exc)}


def first_busy_slot(slots: dict | list) -> dict | None:
    if isinstance(slots, dict):
        if "error" in slots:
            return None
        slots = [slots]
    if not isinstance(slots, list):
        return None
    for slot in slots:
        if isinstance(slot, dict) and slot.get("is_processing"):
            return slot
    return None


def slots_error(slots: dict | list) -> bool:
    return isinstance(slots, dict) and "error" in slots


def slot_state(base: str, timeout: float) -> tuple[str, dict | None]:
    slots = get_slots(base, timeout)
    if slots_error(slots):
        return "unknown", None
    busy = first_busy_slot(slots)
    return ("busy" if busy else "idle"), busy


def wait_until_idle(base: str, timeout: float, poll: float = 2.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        state, _ = slot_state(base, min(5.0, timeout))
        if state == "idle":
            return True
        time.sleep(poll)
    return False


def tokenize(base: str, prompt: str, timeout: float) -> int | None:
    # llama.cpp /v1/tokenize accepts {"input": ...} or {"prompt": ...} depending on build.
    for key in ("input", "prompt"):
        try:
            status, data = post_json(root_base(base), "/tokenize", {key: prompt}, timeout)
            if status == 200 and isinstance(data, dict):
                tokens = data.get("tokens")
                if isinstance(tokens, list) and tokens:
                    return len(tokens)
                for k in ("n_tokens", "count"):
                    if k in data and isinstance(data[k], int):
                        return data[k]
        except Exception:
            continue
    return None


def sample_resources() -> dict:
    out: dict = {}
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=index,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        out["gpus"] = [
            [int(x) for x in line.split(",")]
            for line in proc.stdout.splitlines()
            if line.strip()
        ]
    except Exception as exc:
        out["gpu_error"] = str(exc)
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith(("MemTotal:", "MemAvailable:", "MemFree:")):
                    key, val = line.split(":", 1)
                    out[key.lower()] = int(val.strip().split()[0]) * 1024
    except Exception as exc:
        out["mem_error"] = str(exc)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", required=True, help="e.g. http://127.0.0.1:8082/v1")
    ap.add_argument("--model", required=True, help="exact model id/path from /v1/models")
    ap.add_argument("--prompt-file", help="UTF-8 prompt file (mutually exclusive with --prompt-text)")
    ap.add_argument("--prompt-text", help="literal prompt (mutually exclusive with --prompt-file)")
    ap.add_argument("--output", help="JSONL output path (append); required unless --dry-run/--tokenize-only")
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--rep", type=int, default=1)
    ap.add_argument("--timeout", type=float, default=1200.0)
    ap.add_argument("--wait-ready", action="store_true", help="wait for the slot to idle (up to --wait-timeout) before tokenizing/sending")
    ap.add_argument("--wait-timeout", type=float, default=600.0)
    ap.add_argument("--chat", action="store_true", help="use /v1/chat/completions instead of /v1/completions")
    ap.add_argument("--dry-run", action="store_true", help="tokenize/print only; no inference traffic")
    ap.add_argument("--confirm-traffic", action="store_true", help="required to actually send the request")
    ap.add_argument("--tokenize-only", action="store_true", help="print token count and exit; no inference")
    ap.add_argument("--allow-unknown-tokens", action="store_true", help="continue if /tokenize is unavailable")
    ap.add_argument("--no-sample", action="store_true", help="skip VRAM/RAM sampling")
    args = ap.parse_args()

    if not args.dry_run and not args.tokenize_only and not args.output:
        print("error: --output is required unless --dry-run/--tokenize-only", file=sys.stderr)
        return 2

    state, busy = slot_state(args.base_url, min(10.0, args.timeout))
    busy_info = None
    if busy:
        next_token = busy.get("next_token") or [{}]
        busy_info = {
            "id_task": busy.get("id_task"),
            "n_prompt_tokens": busy.get("n_prompt_tokens"),
            "n_prompt_tokens_processed": busy.get("n_prompt_tokens_processed"),
            "n_decoded": (next_token[0] or {}).get("n_decoded"),
        }

    if args.dry_run or args.tokenize_only:
        if state == "busy":
            print(json.dumps({
                "dry_run": bool(args.dry_run),
                "tokenize_only": bool(args.tokenize_only),
                "slot_busy": True,
                "active": busy_info,
                "note": "refusing to tokenize/send while the slot is processing",
            }, indent=2))
            return 3 if args.dry_run else 5
        if state == "unknown":
            print("error: cannot read /slots; refusing to tokenize/send", file=sys.stderr)
            return 5
    else:
        if state == "busy" and not args.wait_ready:
            print(json.dumps({
                "error": "slot_busy",
                "active": busy_info,
                "note": "refusing to send while the slot is processing; use --wait-ready for a controlled wait",
            }, indent=2))
            return 5
        if state == "busy" and args.wait_ready:
            if not wait_until_idle(args.base_url, args.wait_timeout):
                print(json.dumps({
                    "error": "slot_busy_timeout",
                    "active": busy_info,
                    "wait_timeout_s": args.wait_timeout,
                }, indent=2))
                return 5
            state, busy = slot_state(args.base_url, min(10.0, args.timeout))
            if state != "idle":
                print(json.dumps({"error": "slot_still_busy", "active": busy_info}, indent=2))
                return 5
        if state == "unknown":
            print("error: cannot read /slots; refusing to send", file=sys.stderr)
            return 5

    if bool(args.prompt_file) == bool(args.prompt_text):
        print("error: use exactly one of --prompt-file or --prompt-text", file=sys.stderr)
        return 2
    if args.prompt_file:
        try:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8")
        except Exception as exc:
            print(f"error: cannot read prompt file: {exc}", file=sys.stderr)
            return 2
    else:
        prompt = args.prompt_text or ""

    if not prompt.strip():
        print("error: prompt is empty", file=sys.stderr)
        return 2

    n_tokens = tokenize(args.base_url, prompt, args.timeout)
    if n_tokens is None:
        if not args.allow_unknown_tokens and not args.dry_run:
            print(
                "error: /tokenize failed; pass --allow-unknown-tokens only if you accept "
                "an unverified prompt size",
                file=sys.stderr,
            )
            return 2
        n_tokens = None

    if args.tokenize_only:
        print(json.dumps({"base_url": args.base_url, "model": args.model, "prompt_tokens": n_tokens,
                          "prompt_sha256": sha256_text(prompt), "dry_run": True}, indent=2))
        return 0

    if args.dry_run:
        print(json.dumps({
            "dry_run": True,
            "base_url": args.base_url,
            "model": args.model,
            "slot_state": state,
            "active": busy_info,
            "prompt_chars": len(prompt),
            "prompt_tokens": n_tokens,
            "prompt_sha256": sha256_text(prompt),
            "max_tokens": args.max_tokens,
            "temperature": args.temperature,
            "rep": args.rep,
            "endpoint": "/v1/chat/completions" if args.chat else "/v1/completions",
            "note": "no inference traffic sent",
        }, indent=2))
        return 3

    if not args.confirm_traffic:
        print("error: refusing to send inference traffic without --confirm-traffic "
              "(use --dry-run for a payload check)", file=sys.stderr)
        return 4

    before = None if args.no_sample else sample_resources()
    state, busy = slot_state(args.base_url, min(10.0, args.timeout))
    if state != "idle":
        next_token = (busy or {}).get("next_token") or [{}]
        print(json.dumps({
            "error": "slot_busy_before_send",
            "state": state,
            "active": {
                "id_task": (busy or {}).get("id_task"),
                "n_prompt_tokens": (busy or {}).get("n_prompt_tokens"),
                "n_decoded": (next_token[0] or {}).get("n_decoded"),
            },
        }, indent=2))
        return 5
    payload: dict = {
        "model": args.model,
        "max_tokens": args.max_tokens,
        "temperature": args.temperature,
        "stream": False,
    }
    if args.chat:
        payload["messages"] = [{"role": "user", "content": prompt}]
    else:
        payload["prompt"] = prompt

    result: dict = {
        "timestamp": utc_now(),
        "base_url": args.base_url,
        "model": args.model,
        "rep": args.rep,
        "prompt_chars": len(prompt),
        "prompt_tokens": n_tokens,
        "prompt_sha256": sha256_text(prompt),
        "max_tokens": args.max_tokens,
        "temperature": args.temperature,
        "endpoint": "/v1/chat/completions" if args.chat else "/v1/completions",
        "resources_before": before,
    }

    t0 = time.time()
    try:
        status, data = post_json(
            api_base(args.base_url),
            "/chat/completions" if args.chat else "/completions",
            payload,
            args.timeout,
        )
    except Exception as exc:
        result.update({"ok": False, "error": str(exc), "wall_s": round(time.time() - t0, 3)})
        _append(args.output, result)
        print(json.dumps(result, indent=2))
        return 2

    wall = time.time() - t0
    choices = data.get("choices") or []
    if args.chat:
        content = (choices[0].get("message") or {}).get("content", "") if choices else ""
    else:
        content = (choices[0].get("text") or "") if choices else ""
    timings = data.get("timings") or {}
    result.update({
        "ok": True,
        "http_status": status,
        "wall_s": round(wall, 3),
        "content_preview": content[:500],
        "content_chars": len(content),
        "finish_reason": choices[0].get("finish_reason") if choices else None,
        "usage": data.get("usage"),
        "timings": timings,
        "resources_after": None if args.no_sample else sample_resources(),
    })
    _append(args.output, result)
    print(json.dumps(result, indent=2))
    return 0


def _append(path: str, record: dict) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())