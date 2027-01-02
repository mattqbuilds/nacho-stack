#!/usr/bin/env python3
"""24-hour single-slot soak monitor for the q4xl-8082 production server.

Sends one representative request at a time (concurrency 1), logs per-request
results and periodic host/GPU metrics, and writes:
  - a partial soak-report.json (completed: false) from the start and periodically
  - a final soak-report.json (completed: true/false) only after the full duration
Usage: soak_monitor.py --hours 24 [--slot-url http://127.0.0.1:8082] [--outdir DIR]
"""
import argparse
import json
import os
import random
import signal
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

START = datetime.now(timezone.utc)
STOP = False
EARLY = False
STATE = {
    "start_utc": START.isoformat(timespec="seconds").replace("+00:00", "Z"),
    "requests": 0, "success": 0, "failed": 0, "timeouts": 0,
    "truncated": 0, "errors": [],
    "latencies": [], "completion_tps": [], "prompt_tps": [],
    "vram_start": None, "vram_peak": None, "vram_last": None, "ram_start": None, "ram_end": None,
    "samples": 0,
}


def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def log(msg):
    print(f"[{utcnow()}] {msg}", flush=True)


def nvidia():
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=index,memory.used,memory.total,utilization.gpu,temperature.gpu",
             "--format=csv,noheader,nounits"],
            text=True, stderr=subprocess.DEVNULL, timeout=10)
        gpus = []
        for line in out.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 5:
                gpus.append({"index": int(parts[0]), "used_mib": int(parts[1]),
                             "total_mib": int(parts[2]), "util_pct": int(parts[3]),
                             "temp_c": int(parts[4])})
        return gpus
    except Exception as e:
        return {"error": str(e)}


def container_stats():
    try:
        out = subprocess.check_output(
            ["podman", "stats", "--no-stream", "--format",
             "{{.MemUsage}}|{{.CPUPerc}}|{{.Pids}}", "q4xl-8082"],
            text=True, stderr=subprocess.DEVNULL, timeout=15)
        mem, cpu, pids = (out.strip().split("|") + ["", "", ""])[:3]
        return {"mem": mem, "cpu_pct": cpu, "pids": pids}
    except Exception as e:
        return {"error": str(e)}


def ram_available_mib():
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except Exception:
        pass
    return None


def health():
    try:
        with urlopen("http://127.0.0.1:8082/health", timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


def model_id(base):
    try:
        with urlopen(base + "/models", timeout=10) as r:
            return json.loads(r.read())["data"][0]["id"]
    except Exception as e:
        log(f"INFRA-ERROR cannot list models: {e}")
        return None


# Budgets raised to 1024 on 2026-12-31: with the original 256-384 budgets the
# reasoning model exhausted max_tokens on reasoning_content (content_len=0,
# finish=length) for 3 of 4 probed prompts, which would fail the 99% success
# gate even on a perfectly healthy server. Probe: same prompts @1024 ->
# finish=stop, content 848 chars, 478 completion tokens, ~30s wall. Smoke run
# 2027-01-02: 1 of 8 prompts still exhausted 1024 (len=0), so budgets = 2048.
PROMPTS = [
    ("Explain in three sentences how a GPU schedules work across streaming multiprocessors.", 2048),
    ("Write a Python function that reverses a linked list iteratively, with a short docstring.", 2048),
    ("Summarize the following in exactly three bullet points: The harness sends a single request at a time to the production slot. Each request is logged with latency, token counts, and throughput. The soak monitors GPU memory, host RAM, CPU load, and container health every five minutes. A partial report is written while the run is in progress, and a final report is written only after the full duration.", 2048),
    ("What are the tradeoffs between quantized and full-precision inference for a 35B parameter model on dual 3060 cards? Keep the answer under 150 words.", 2048),
    ("Write a bash one-liner that finds the largest files under /var/log and prints the top five with sizes.", 2048),
    ("Describe the difference between passkey and OAuth token revocation for a long-lived session. Use a short example.", 2048),
    ("Explain why MTP speculative decoding can speed up inference and what limits its benefit.", 2048),
    ("Write a SQL query that returns the top 10 customers by order value in the last 90 days, including their names.", 2048),
    ("Summarize the following in two sentences: The container was stopped for a GPU maintenance window, then restarted and verified with a completion marker and a seven-check tool harness. The model configuration was compared against the pre-window snapshot and matched on command, entrypoint, mounts, read-write mode, and restart policy.", 2048),
    ("Give a concise checklist for validating that a local inference container restored correctly after a restart.", 2048),
    ("Explain the difference between prefill and decode throughput, and why they matter for interactive chat.", 2048),
    ("Write a short Python snippet that retries an HTTP request three times with exponential backoff, including a timeout.", 2048),
    ("What are the main risks of running a 24-hour soak on a single GPU slot, and how would you detect memory growth or stuck processes?", 2048),
    ("Explain in plain language how speculative decoding drafts and verifies tokens, and why acceptance rate matters.", 2048),
    ("Write a regular expression that matches a ISO-8601 date and a short note on a common failure mode.", 2048),
    ("Summarize the following in three bullets: The soak runs for 24 hours with one request at a time. It records latency, prompt and completion throughput, GPU VRAM, host RAM, CPU load, and container health. A partial report is available during the run; the final report is written only after the full duration and includes error counts and memory growth.", 2048),
]


def request_one(base, mid, prompt, max_tokens, timeout=180):
    body = {"model": mid, "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens, "temperature": 0, "stream": False}
    req = Request(base + "/chat/completions", data=json.dumps(body).encode(),
                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urlopen(req, timeout=timeout) as r:
        resp = json.loads(r.read())
    wall = round(time.time() - t0, 3)
    try:
        msg = resp["choices"][0]["message"]
        content = (msg.get("content") or "").strip()
        finish = resp["choices"][0].get("finish_reason", "")
        usage = resp.get("usage", {})
        timings = resp.get("timings", {}) or {}
        prompt_tokens = usage.get("prompt_tokens") or timings.get("prompt_n")
        completion_tokens = usage.get("completion_tokens") or timings.get("predicted_n")
        prompt_tps = timings.get("prompt_per_second")
        completion_tps = timings.get("predicted_per_second")
        return {"wall_s": wall, "content_len": len(content), "finish_reason": finish,
                "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                "prompt_tps": prompt_tps, "completion_tps": completion_tps,
                "ok": bool(content) and finish in ("stop", "length")}
    except Exception as e:
        return {"wall_s": wall, "error": f"parse: {e}", "ok": False}


def sample_metrics(tag):
    g = nvidia()
    vram = None
    if isinstance(g, list):
        vram = sum(x["used_mib"] for x in g if isinstance(x, dict))
        peak = max([x["used_mib"] for x in g if isinstance(x, dict)] or [0])
    else:
        peak = None
    ram = ram_available_mib()
    cs = container_stats()
    rec = {"ts": utcnow(), "tag": tag, "gpus": g, "vram_used_mib": vram, "ram_available_mib": ram,
           "load1": round(os.getloadavg()[0], 2), "container": cs, "health": health()}
    STATE["samples"] += 1
    STATE["ram_end"] = ram
    if vram is not None:
        if STATE["vram_start"] is None:
            STATE["vram_start"] = vram
        STATE["vram_peak"] = max(STATE["vram_peak"] or 0, vram)
        STATE["vram_last"] = vram
    return rec


def write_report(final=False):
    elapsed = (datetime.now(timezone.utc) - START).total_seconds() / 3600
    ok = STATE["success"]
    total = STATE["requests"]
    lat = sorted(STATE["latencies"])
    def pct(p):
        if not lat:
            return None
        return round(lat[min(len(lat) - 1, int(len(lat) * p))], 1)
    cps = [x for x in STATE["completion_tps"] if x]
    report = {
        "start_utc": STATE["start_utc"],
        "end_utc": utcnow() if final else None,
        "hours": round(elapsed, 2) if final else round(elapsed, 2),
        "completed": bool(final and elapsed >= 24 - 0.05),
        "overall": None,
        "status": "COMPLETE" if final else "RUNNING",
        "requests": {"total": total, "success": ok, "failed": STATE["failed"],
                     "timeouts": STATE["timeouts"], "truncated": STATE["truncated"]},
        "success_rate": round(ok / total, 4) if total else 0,
        "latency_ms": {"p50": pct(0.50), "p95": pct(0.95), "max": round(max(lat), 1) if lat else None},
        "throughput": {"completion_tps_median": round(statistics.median(cps), 2) if cps else None,
                       "completion_tps_min": round(min(cps), 2) if cps else None,
                       "prompt_tps_median": round(statistics.median([x for x in STATE["prompt_tps"] if x]), 2) if any(STATE["prompt_tps"]) else None},
        "vram_mib": {"start": STATE["vram_start"], "peak": STATE["vram_peak"], "end": STATE.get("vram_last") or STATE["vram_start"]},
        "ram_available_mib_end": STATE["ram_end"],
        "errors": STATE["errors"][:100],
        "slot_health": "healthy" if health() else "unhealthy",
        "compression_events": [],
        "notes": ("24h soak completed." if final else
                  "24h soak in progress; partial report updated periodically."),
    }
    if final:
        vram_growth = (STATE["vram_peak"] - STATE["vram_start"]) if (STATE["vram_start"] is not None and STATE["vram_peak"] is not None) else None
        report["vram_mib"]["growth"] = vram_growth
        allowed_errors = max(2, int(0.002 * total))
        good = (STATE["timeouts"] == 0 and total > 0 and (ok / total) >= 0.99 and
                len(STATE["errors"]) <= allowed_errors and (vram_growth is None or vram_growth < 1024))
        report["overall"] = "PASS" if good else "FAIL"
        report["status"] = "COMPLETE"
    else:
        report["overall"] = None
    return report


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--slot-url", default="http://127.0.0.1:8082")
    ap.add_argument("--outdir", default="/var/srv/data/ai/jarvis/afk-mission/soak")
    ap.add_argument("--report", default="/var/srv/data/ai/jarvis/afk-mission/soak-report.json")
    ap.add_argument("--repo-evidence", default=None)
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    jsonl = os.path.join(args.outdir, "soak.jsonl")
    metrics_csv = os.path.join(args.outdir, "metrics.csv")
    mid = model_id(args.slot_url)
    if not mid:
        write_json(args.report, {"start_utc": STATE["start_utc"], "completed": False, "overall": "BLOCKED",
                                "status": "BLOCKED", "errors": ["cannot list model"],
                                "notes": "Soak could not start: model endpoint unreachable."})
        log("BLOCKED: model endpoint unreachable")
        return 2
    if not os.path.exists(metrics_csv):
        with open(metrics_csv, "w") as f:
            f.write("ts,tag,gpu0_used_mib,gpu0_total_mib,gpu0_util,ram_available_mib,load1,container_mem,container_cpu_pct,health\n")
    # Warm-up: let the slot settle and get a non-empty response before counting.
    # 2026-12-31 fix: this is a reasoning model. The old max_tokens=16 warm-up
    # was fully consumed by reasoning_content (finish=length, content_len=0), so
    # the gate could never pass — unit jarvis-soak-20261231d stalled BLOCKED at
    # 2026-12-31T14:27:33Z (exit 2). Use a trivial prompt with a budget that fits
    # reasoning + answer (probe: "Reply with exactly: ready" @512 -> finish=stop,
    # content_len=5, 1.7s on an idle slot). Timeout is generous because the single
    # slot can queue behind long interactive generations (observed: 96s queue wait,
    # 115s generation task 124771). Every attempt is logged for forensics.
    warm = False
    for attempt in range(1, 25):
        try:
            r = request_one(args.slot_url, mid, "Reply with exactly: ready", 512, timeout=300)
            if r.get("ok") and (r.get("content_len") or 0) > 0:
                warm = True
                log(f"WARMUP OK in {r.get('wall_s')}s (attempt {attempt})")
                break
            log(f"WARMUP attempt {attempt} not ready: finish={r.get('finish_reason')} "
                f"len={r.get('content_len')} err={r.get('error')}")
        except Exception as e:
            log(f"WARMUP attempt {attempt} error: {e}")
        time.sleep(5)
    if not warm:
        write_json(args.report, {"start_utc": STATE["start_utc"], "completed": False, "overall": "BLOCKED",
                                "status": "BLOCKED", "errors": ["warmup failed"],
                                "notes": "Soak could not start: model did not return a non-empty warm-up response."})
        log("BLOCKED: warm-up failed")
        return 2
    write_json(args.report, write_report(final=False))
    log(f"SOAK START hours={args.hours} model={mid} out={args.outdir}")
    end_at = time.time() + args.hours * 3600
    idx = 0
    last_report = 0.0
    last_metrics = 0.0
    while not STOP and time.time() < end_at:
        prompt, max_tokens = PROMPTS[idx % len(PROMPTS)]
        idx += 1
        rec = {"ts": utcnow(), "kind": "request"}
        try:
            # timeout=300 to match warm-up: measured 96s queue wait under
            # single-slot contention; gate requires timeouts == 0.
            r = request_one(args.slot_url, mid, prompt, max_tokens, timeout=300)
            rec.update(r)
            STATE["requests"] += 1
            if r.get("ok"):
                STATE["success"] += 1
                STATE["latencies"].append(r["wall_s"] * 1000)
                if r.get("completion_tps"):
                    STATE["completion_tps"].append(r["completion_tps"])
                if r.get("prompt_tps"):
                    STATE["prompt_tps"].append(r["prompt_tps"])
                if r.get("finish_reason") == "length":
                    STATE["truncated"] += 1
            else:
                STATE["failed"] += 1
                err = r.get("error") or f"bad response finish={r.get('finish_reason')} len={r.get('content_len')}"
                STATE["errors"].append({"ts": utcnow(), "error": err})
                rec["error"] = err
        except Exception as e:
            STATE["requests"] += 1
            STATE["failed"] += 1
            if "timed out" in str(e).lower():
                STATE["timeouts"] += 1
            STATE["errors"].append({"ts": utcnow(), "error": str(e)})
            rec["error"] = str(e)
        with open(jsonl, "a") as f:
            f.write(json.dumps(rec) + "\n")
        now = time.time()
        if now - last_metrics >= 300:
            m = sample_metrics("interval")
            with open(metrics_csv, "a") as f:
                g = m["gpus"] if isinstance(m["gpus"], list) else []
                g0 = g[0] if g and isinstance(g[0], dict) else {}
                cs = m.get("container") or {}
                f.write(",".join([
                    m["ts"], "interval",
                    str(g0.get("used_mib", "")), str(g0.get("total_mib", "")), str(g0.get("util_pct", "")),
                    str(m.get("ram_available_mib", "")), str(m.get("load1", "")),
                    str(cs.get("mem", "")), str(cs.get("cpu_pct", "")), str(m.get("health", ""))
                ]) + "\n")
            last_metrics = now
        if now - last_report >= 600:
            write_json(args.report, write_report(final=False))
            last_report = now
            log(f"progress requests={STATE['requests']} success={STATE['success']} "
                f"errors={len(STATE['errors'])} vram_peak={STATE['vram_peak']} "
                f"elapsed={round((time.time() - START.timestamp()) / 3600, 2)}h")
        time.sleep(5)
    if EARLY:
        partial = write_report(final=False)
        write_json(args.report, partial)
        log("SOAK STOPPED EARLY; partial report written (completed=false)")
        return 0
    final = write_report(final=True)
    write_json(args.report, final)
    if args.repo_evidence:
        os.makedirs(os.path.dirname(args.repo_evidence), exist_ok=True)
        write_json(args.repo_evidence, final)
    log(f"SOAK END overall={final.get('overall')} requests={STATE['requests']} "
        f"success={STATE['success']} errors={len(STATE['errors'])}")
    return 0 if final.get("overall") == "PASS" else 1


def _handle_sigterm(signum, frame):
    global STOP, EARLY
    STOP = True
    EARLY = True


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _handle_sigterm)
    sys.exit(main())
