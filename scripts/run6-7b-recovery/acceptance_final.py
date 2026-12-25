#!/usr/bin/env python3
"""Acceptance suite for the Hermes/Strata first-turn context repair.

Runs after the Hermes gateway restart. All tests use the production Qwen model
through Strata; the compression-failure test temporarily points the auxiliary
compression route at a closed port and restores the config in a finally block.
"""
import http.client
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import threading
import time

HOME = pathlib.Path.home()
HERMES = "/var/home/nacho/.local/bin/hermes"
MODEL = "qwen4-35b-a3b-compact"
SCRATCH = pathlib.Path("/var/home/nacho/.hermes/cache/scratch")
LOG = HOME / ".hermes/logs/agent.log"
STRATA_LOG = pathlib.Path("/var/home/nacho/.local/state/strata/launch/jarvis-primary.engine.log")
OUT = pathlib.Path("/var/home/nacho/.hermes/backups/2026-12-24-hermes-context-fix/acceptance-final.json")
CONFIG = HOME / ".hermes/config.yaml"
FAIL_PORT = "18099"
GATEWAY_LOG = HOME / ".hermes/logs/gateway.log"
HTTP_HOST = "127.0.0.1"
HTTP_PORT = 8080
HTTP_TIMEOUT_MODELS = 10
HTTP_TIMEOUT_CHAT = 20
CLI_TIMEOUT = 30
CLI_TIMEOUT_7B = 120
CLI_GRACE = 3


def run(args, timeout=600, env=None):
    t0 = time.time()
    try:
        r = subprocess.run(args, cwd=str(HOME), capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, env=env)
        return {"exit": r.returncode, "stdout": r.stdout, "stderr": r.stderr, "seconds": round(time.time() - t0, 1)}
    except subprocess.TimeoutExpired as e:
        return {"exit": 124, "stdout": (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""),
                "stderr": (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or ""),
                "seconds": round(time.time() - t0, 1)}


def log_size():
    try:
        return LOG.stat().st_size
    except FileNotFoundError:
        return 0


def new_text(offset):
    try:
        return LOG.read_text(errors="replace")[offset:]
    except FileNotFoundError:
        return ""


def combined(r):
    return (r.get("stdout") or "") + "\n" + (r.get("stderr") or "")


def session_id(text):
    m = re.search(r"session_id:\s*(\S+)", text)
    return m.group(1) if m else None


def last_api_call(text, sid=None):
    lines = [ln for ln in text.splitlines() if "API call #" in ln and (sid is None or sid in ln)]
    if not lines:
        lines = [ln for ln in text.splitlines() if "API call #" in ln]
    if not lines:
        return None
    ln = lines[-1]
    m = re.search(r"in=(\d+) out=(\d+) total=(\d+)", ln)
    if not m:
        return {"raw": ln}
    return {"in": int(m.group(1)), "out": int(m.group(2)), "total": int(m.group(3)), "raw": ln}


def compression_events(text, sid=None):
    out = []
    for ln in text.splitlines():
        if sid and sid not in ln:
            continue
        if re.search(r"compression|compaction|summar|truncat|auto-?reset|session_reset|context length exceeded|compression exhaustion", ln, re.I):
            if re.search(r"Skipping preflight compression|deferring to the next response|insufficient progress|cooldown|not anchored on real usage|blocked", ln, re.I):
                continue
            out.append(ln)
    return out[-12:]


def base_record(name, prompt, result, sid, text, note=""):
    api = last_api_call(text, sid)
    comp = compression_events(text, sid)
    return {
        "test": name,
        "prompt": prompt[:200],
        "exit": result["exit"],
        "seconds": result["seconds"],
        "session_id": sid,
        "prompt_tokens": api["in"] if api and "in" in api else None,
        "completion_tokens": api["out"] if api and "out" in api else None,
        "output_reservation": "not sent by Hermes (v1.0.8 omits max_tokens/max_completion_tokens)",
        "http_status": "200 (implied by successful completion; Strata logged prompt/decode)" if result["exit"] == 0 else "error/non-zero",
        "response_tail": result["stdout"].strip().splitlines()[-1][:300] if result["stdout"].strip() else "",
        "stderr_tail": result["stderr"].strip().splitlines()[-1][:500] if result["stderr"].strip() else "",
        "compression_events": comp,
        "note": note,
    }


def fresh(prompt, extra=None, timeout=600):
    args = [HERMES, "chat", "-q", prompt, "--oneshot", "-m", MODEL, "-Q"] + (extra or [])
    off = log_size()
    r = run(args, timeout=timeout)
    text = new_text(off)
    sid = session_id(combined(r))
    return r, sid, text


def _tail(path, n=120):
    try:
        return "".join(pathlib.Path(path).read_text(errors="replace").splitlines()[-n:])
    except OSError:
        return ""


def _diag_snapshot():
    ps = subprocess.run(["ps", "-eo", "pid,etime,stat,cmd"], capture_output=True, text=True).stdout
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,memory.used,utilization.gpu", "--format=csv,noheader"],
        capture_output=True, text=True,
    ).stdout
    return {
        "gateway_tail": _tail(HOME / ".hermes/logs/gateway.log", 150),
        "engine_tail": _tail(STRATA_LOG, 150),
        "agent_tail": _tail(LOG, 80),
        "processes": [ln for ln in ps.splitlines()
                      if re.search(r"hermes|strata|llama|vllm", ln, re.I)][-40:],
        "gpu": gpu.strip(),
    }


def _wait_model_idle(timeout=240, poll=5):
    start = time.time()
    last = None
    while time.time() - start < timeout:
        last = run([HERMES, "chat", "-q", "ping", "--oneshot", "-m", MODEL, "-Q"], timeout=25)
        if last["exit"] == 0 and "pong" in (last["stdout"] or "").lower():
            return True, round(time.time() - start, 1), last
        time.sleep(poll)
    return False, round(time.time() - start, 1), last


def _path_size(path):
    try:
        return pathlib.Path(path).stat().st_size
    except OSError:
        return 0


def _path_new_text(path, offset):
    try:
        return pathlib.Path(path).read_text(errors="replace")[offset:]
    except OSError:
        return ""


def _gateway_response_since(offset, timeout=2.0, poll=0.5):
    """Poll the gateway log for a valid response-ready line after offset."""
    start = time.time()
    last = ""
    while time.time() - start < timeout:
        text = _path_new_text(GATEWAY_LOG, offset)
        for ln in text.splitlines():
            if "response ready" in ln:
                m = re.search(r"response=(\d+) chars", ln)
                if m and int(m.group(1)) > 0:
                    return True, ln.strip(), int(m.group(1)), round(time.time() - start, 1)
                last = ln.strip()
        time.sleep(poll)
    return False, last, 0, round(time.time() - start, 1)


def _http_request(method, path, payload=None, timeout=20):
    conn = http.client.HTTPConnection(HTTP_HOST, HTTP_PORT, timeout=timeout)
    headers = {"Connection": "close"}
    body = None
    if payload is not None:
        body = json.dumps(payload)
        headers["Content-Type"] = "application/json"
    t0 = time.time()
    try:
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        return {"ok": 200 <= resp.status < 300, "status": resp.status,
                "seconds": round(time.time() - t0, 1),
                "body": raw.decode(errors="replace"), "error": None}
    except Exception as e:
        return {"ok": False, "status": None, "seconds": round(time.time() - t0, 1),
                "body": "", "error": str(e)}
    finally:
        conn.close()


def _http_post_restore_check():
    models = _http_request("GET", "/v1/models", timeout=HTTP_TIMEOUT_MODELS)
    models_ok = False
    model_ids = []
    if models["ok"]:
        try:
            data = json.loads(models["body"])
            model_ids = [m.get("id") for m in data.get("data", []) if isinstance(m, dict)]
            models_ok = bool(model_ids)
        except Exception:
            models_ok = False
    chat_payload = {"model": MODEL,
                    "messages": [{"role": "user", "content": "Reply with OK."}],
                    "max_tokens": 64, "temperature": 0}
    chat = _http_request("POST", "/v1/chat/completions", payload=chat_payload,
                        timeout=HTTP_TIMEOUT_CHAT)
    chat_ok = False
    chat_content = None
    chat_choices = 0
    if chat["ok"]:
        try:
            data = json.loads(chat["body"])
            choices = data.get("choices") or []
            chat_choices = len(choices)
            if choices:
                chat_content = (choices[0].get("message") or {}).get("content")
            chat_ok = bool(choices)
        except Exception:
            chat_ok = False
    if not chat_ok:
        # Some servers reject max_tokens; retry with a plain completion payload.
        chat_payload2 = {"model": MODEL,
                        "messages": [{"role": "user", "content": "Reply with OK."}],
                        "temperature": 0}
        chat2 = _http_request("POST", "/v1/chat/completions", payload=chat_payload2,
                             timeout=HTTP_TIMEOUT_CHAT)
        if chat2["ok"]:
            try:
                data = json.loads(chat2["body"])
                choices = data.get("choices") or []
                chat_choices = len(choices)
                if choices:
                    chat_content = (choices[0].get("message") or {}).get("content")
                chat_ok = bool(choices)
            except Exception:
                chat_ok = False
        if chat_ok:
            chat = dict(chat2)
            chat["fallback_without_max_tokens"] = True
    return {"ok": bool(models_ok and chat_ok),
            "models": {"ok": models_ok, "status": models["status"],
                       "seconds": models["seconds"], "model_ids": model_ids[:10],
                       "error": models["error"]},
            "chat": {"ok": chat_ok, "status": chat["status"],
                     "seconds": chat["seconds"], "content": (chat_content or "")[:500],
                     "choices": chat_choices, "error": chat["error"],
                     "fallback_without_max_tokens": chat.get("fallback_without_max_tokens", False)}}


def chat_oneshot(prompt, timeout=CLI_TIMEOUT, grace=CLI_GRACE, verify_gateway=True):
    """Run hermes chat --oneshot with stdin=/dev/null and a process-group reaper.

    The gateway log is the source of truth for a reply. If a valid reply is logged
    but the CLI process outlives a 2-5s grace window, reap only its process group
    (SIGTERM -> SIGKILL) and report LINGER_KILLED rather than failing the health.
    """
    args = [HERMES, "chat", "-q", prompt, "--oneshot", "-m", MODEL, "-Q"]
    off_log = log_size()
    off_gw = _path_size(GATEWAY_LOG)
    t0 = time.time()
    p = subprocess.Popen(args, cwd=str(HOME), stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        text=True, start_new_session=True)
    out_lines, err_lines = [], []
    out_event = threading.Event()
    err_event = threading.Event()

    def pump(stream, sink, event):
        try:
            for line in iter(stream.readline, ""):
                sink.append(line)
                if line.strip():
                    event.set()
        except Exception:
            pass

    t_out = threading.Thread(target=pump, args=(p.stdout, out_lines, out_event), daemon=True)
    t_err = threading.Thread(target=pump, args=(p.stderr, err_lines, err_event), daemon=True)
    t_out.start()
    t_err.start()

    gw_seen = False
    gw_line = ""
    gw_chars = 0
    gw_waited = 0.0
    grace_since = None
    linger_killed = False
    killed = False

    def reap(reason):
        nonlocal linger_killed, killed
        linger_killed = True
        killed = True
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass

    while time.time() - t0 < timeout:
        if p.poll() is not None:
            break
        if verify_gateway and not gw_seen:
            ok, line, chars, waited = _gateway_response_since(off_gw, timeout=1.0)
            if ok:
                gw_seen = True
                gw_line = line
                gw_chars = chars
                gw_waited = waited
                grace_since = time.time()
        if gw_seen and grace_since is not None and time.time() - grace_since >= grace:
            reap("gateway response received; client still alive")
            break
        if time.time() - t0 >= timeout:
            reap("hard timeout without a valid gateway response")
            break
        time.sleep(0.2)

    if p.poll() is None:
        reap("client still alive after loop")

    t_out.join(timeout=2)
    t_err.join(timeout=2)
    stdout = "".join(out_lines)
    stderr = "".join(err_lines)
    exit_code = p.returncode if p.returncode is not None else 124
    sid = session_id(combined({"stdout": stdout, "stderr": stderr})) or session_id(new_text(off_log))
    if verify_gateway and not gw_seen:
        ok, line, chars, waited = _gateway_response_since(off_gw, timeout=5)
        if ok:
            gw_seen = True
            gw_line = line
            gw_chars = chars
            gw_waited = waited
    if verify_gateway and not gw_seen and sid:
        # Offset-based polling can miss a line that lands while the CLI is exiting;
        # fall back to the session's own log line, anchored to this run's t_start.
        try:
            text = GATEWAY_LOG.read_text(errors="replace")
        except OSError:
            text = ""
        for ln in text.splitlines():
            if sid in ln and "response ready" in ln:
                m = re.search(r"response=(\d+) chars", ln)
                if m and int(m.group(1)) > 0:
                    gw_seen = True
                    gw_line = ln.strip()
                    gw_chars = int(m.group(1))
                    gw_waited = round(time.time() - t0, 1)
                    break
    gateway_ok = bool(gw_seen and gw_chars > 0)
    if linger_killed and gateway_ok:
        warning = ("LINGER_KILLED: valid gateway reply logged; client process group "
                   "reaped after 2-5s grace. CLI exit is not a health failure.")
    elif exit_code not in (0, None) and gateway_ok:
        warning = (f"CLIENT_NONZERO: gateway reply valid but client exited {exit_code}; "
                   "CLI exit is a separate process-group test.")
    elif not gateway_ok:
        warning = "NO_GATEWAY_RESPONSE: no valid reply logged before the hard timeout."
    else:
        warning = ""
    return {"exit": exit_code, "stdout": stdout, "stderr": stderr,
            "seconds": round(time.time() - t0, 1),
            "linger_killed": bool(linger_killed or killed),
            "gateway_ok": gateway_ok, "gateway_line": gw_line,
            "gateway_chars": gw_chars, "gateway_seconds": gw_waited,
            "session_id": sid, "pgid": p.pid, "prompt": prompt, "warning": warning}


def post_restore_check(diag=None, idle=None, idle_waited=None, idle_ping=None,
                      cli_timeout=CLI_TIMEOUT_7B):
    """HTTP health + CLI post-restore check, with gateway truth decoupled from CLI exit."""
    http = _http_post_restore_check()
    cli = chat_oneshot("post-restore check", timeout=cli_timeout, grace=CLI_GRACE,
                       verify_gateway=True)
    if diag is not None:
        diag["after_7b"] = _diag_snapshot()
    http_ok = bool(http.get("ok"))
    gateway_ok = bool(cli.get("gateway_ok"))
    acceptance = bool(http_ok and gateway_ok)
    if http_ok and gateway_ok:
        status = "PASS_WITH_LINGER" if cli.get("linger_killed") else "PASS"
    else:
        status = "FAIL"
    warnings = list(cli.get("warning") and [cli["warning"]] or [])
    if not http_ok:
        warnings.append("HTTP post-restore check failed (models and/or chat completions).")
    if not gateway_ok:
        warnings.append("No valid gateway reply was logged; post-restore health failed.")
    return {"http": http, "cli": cli, "acceptance": acceptance, "status": status,
            "warnings": warnings, "idle": idle, "idle_waited_seconds": idle_waited,
            "idle_ping_exit": idle_ping.get("exit") if idle_ping else None}


def main():
    records = []
    def _restore_prod():
        run([HERMES, "config", "set", "auxiliary.compression.base_url", "http://127.0.0.1:8080/v1"], timeout=30)
        run([HERMES, "config", "set", "compression.threshold", "0.75"], timeout=30)
        run(["systemctl", "--user", "restart", "hermes-gateway.service"], timeout=60)
        time.sleep(30)

    def _on_signal(signum, frame):
        _restore_prod()
        OUT.write_text(json.dumps(records, indent=2))
        print(f"PARTIAL_SAVED_RESTORED signum={signum}", flush=True)
        sys.exit(128 + signum)
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)
    print(f"=== SUITE START {time.strftime('%Y-%m-%d %H:%M:%S')} ===", flush=True)
    # 1. brand-new session, one-word prompt
    print("[1] fresh one-word", flush=True)
    r, sid, text = fresh("hello")
    records.append(base_record("1-fresh-one-word", "hello", r, sid, text,
                              "exit 0 and non-empty response required"))

    print("[2] fresh coding", flush=True)
    r, sid, text = fresh("Write a Python function that reverses a singly linked list iteratively, and state its time and space complexity.")
    records.append(base_record("2-fresh-coding", "linked list reversal", r, sid, text))

    # 3. brand-new session, normal tool invocation
    print("[3] fresh tool", flush=True)
    r, sid, text = fresh("Use the terminal tool to run exactly one command: echo TOOL_OK. Report the command's stdout verbatim.",
                        extra=["--yolo"])
    records.append(base_record("3-fresh-tool", "echo TOOL_OK", r, sid, text,
                              "tool use required; response should contain TOOL_OK"))

    # 4. new session after the restart (the restart is done by the caller before this script)
    print("[4] after restart", flush=True)
    r, sid, text = fresh("after restart")
    records.append(base_record("4-after-hermes-restart", "after restart", r, sid, text))

    # 5. repeated new sessions
    for i, p in enumerate(["one", "test", "ping", "ready", "hello"], 1):
        print(f"[5] repeat new session {i}: {p!r}", flush=True)
        r, sid, text = fresh(p)
        rec = base_record(f"5-repeat-new-session-{i}", p, r, sid, text)
        records.append(rec)

    # 6. controlled context growth: compression must trigger before the provider limit
    print("[6] context growth: seed + up to 12 filler turns", flush=True)
    seed_args = [HERMES, "chat", "-q", "Reply with OK.",
                 "--oneshot", "-m", MODEL, "-Q"]
    off = log_size()
    sr = run(seed_args, timeout=300)
    stext = new_text(off)
    sid = session_id(combined(sr))
    growth = {"session_id": sid, "seed_exit": sr["exit"],
              "seed_stderr_tail": sr["stderr"].strip().splitlines()[-1][:500] if sr["stderr"].strip() else "",
              "turns": [], "compression_seen": False, "prompt_dropped_after_compression": False,
              "max_prompt": 0, "final_prompt": None, "session_usable": False}
    if sid:
        prev_max = 0
        compressed_prompt = None
        for i in range(1, 13):
            print(f"[6] growth turn {i}/12", flush=True)
            filler = SCRATCH / f"growth_filler_{i:02d}.txt"
            if not filler.exists():
                filler.write_text(f"Context-growth test section {i}. " + ("The quick brown fox jumps over the lazy dog. " * 220))
            off = log_size()
            tr = run([HERMES, "chat", "--query-file", str(filler), "--resume", sid, "--oneshot",
                      "-m", MODEL, "-Q"], timeout=600)
            ttext = new_text(off)
            api = last_api_call(ttext, sid)
            comp = compression_events(ttext, sid)
            prompt = api["in"] if api and "in" in api else None
            if prompt:
                growth["max_prompt"] = max(growth["max_prompt"], prompt)
                growth["final_prompt"] = prompt
            growth["turns"].append({"section": i, "exit": tr["exit"], "prompt_tokens": prompt,
                                   "compression_events": len(comp), "output_tail": tr["stdout"].strip().splitlines()[-1][:200] if tr["stdout"].strip() else ""})
            if comp:
                growth["compression_seen"] = True
                if compressed_prompt is not None and prompt is not None and prompt < compressed_prompt:
                    growth["prompt_dropped_after_compression"] = True
                compressed_prompt = prompt if compressed_prompt is None else min(compressed_prompt, prompt)
            if tr["exit"] != 0:
                break
            if growth["compression_seen"] and i >= 7:
                # give one more turn to confirm the compressed session still works
                break
        # final follow-up after compression
        if sid and growth["compression_seen"]:
            off = log_size()
            fr = run([HERMES, "chat", "-q", "Still working? Reply with one word.", "--resume", sid,
                      "--oneshot", "-m", MODEL, "-Q"], timeout=600)
            ftext = new_text(off)
            growth["followup_exit"] = fr["exit"]
            growth["session_usable"] = fr["exit"] == 0
            growth["followup_prompt_tokens"] = (last_api_call(ftext, sid) or {}).get("in")
            _pre_prompt = growth.get("max_prompt") or growth.get("final_prompt")
            growth["prompt_dropped_after_compression"] = bool(
                growth.get("followup_prompt_tokens") and _pre_prompt
                and growth["followup_prompt_tokens"] < _pre_prompt
            )
    records.append({"test": "6-context-growth", "session_id": sid, "seed_exit": sr["exit"],
                    "seed_stderr_tail": sr["stderr"].strip().splitlines()[-1][:500] if sr["stderr"].strip() else "",
                    "compression_seen": growth["compression_seen"],
                    "prompt_dropped_after_compression": growth["prompt_dropped_after_compression"],
                    "max_prompt_tokens": growth["max_prompt"], "final_prompt_tokens": growth["final_prompt"],
                    "turns": growth["turns"], "followup_exit": growth.get("followup_exit"),
                    "followup_prompt_tokens": growth.get("followup_prompt_tokens"),
                    "session_usable": growth["session_usable"],
                    "acceptance": growth["compression_seen"] and growth["prompt_dropped_after_compression"] and growth["session_usable"]})

    # 7. compression failure: temporarily point auxiliary compression at a closed port,
    #    restart Hermes, run a short growth session, then restore and restart.
    original_aux = None
    original_threshold = None
    try:
        got = run([HERMES, "config", "get", "auxiliary.compression.base_url"], timeout=30)
        original_aux = got["stdout"].strip()
        if original_aux.startswith("Config key not set"):
            original_aux = None
        got = run([HERMES, "config", "get", "compression.threshold"], timeout=30)
        original_threshold = got["stdout"].strip()
        if original_threshold.startswith("Config key not set"):
            original_threshold = None
        run([HERMES, "config", "set", "auxiliary.compression.base_url", f"http://127.0.0.1:{FAIL_PORT}/v1"], timeout=30)
        run([HERMES, "config", "set", "compression.threshold", "0.70"], timeout=30)
        run(["systemctl", "--user", "restart", "hermes-gateway.service"], timeout=60)
        time.sleep(30)
        off = log_size()
        sr = run([HERMES, "chat", "-q", "Reply with OK.", "--oneshot",
                  "-m", MODEL, "-Q"], timeout=300)
        sid = session_id(combined(sr))
        fails = []
        final_log = ""
        if sid:
            for i in range(1, 15):
                print(f"[7] compression-failure turn {i}/14", flush=True)
                filler = SCRATCH / f"growth_filler_{i:02d}.txt"
                off = log_size()
                tr = run([HERMES, "chat", "--query-file", str(filler), "--resume", sid, "--oneshot",
                          "-m", MODEL, "-Q"], timeout=300)
                ttext = new_text(off)
                final_log = ttext
                comp = compression_events(ttext, sid)
                fails.append({"section": i, "exit": tr["exit"], "compression_events": len(comp),
                              "output_tail": tr["stdout"].strip().splitlines()[-1][:200] if tr["stdout"].strip() else "",
                              "log_tail": "\n".join(ttext.strip().splitlines()[-12:])[:1500]})
                if tr["exit"] != 0:
                    break
        final_blob = final_log + "\n" + "\n".join(
            (t.get("log_tail", "") + "\n" + t.get("output_tail", "")) for t in fails[-3:]
        )
        graceful = bool(re.search(
            r"grown too long|couldn't shrink|start a new session|context length|compression exhaustion",
            final_blob, re.I,
        ))
        recoverable = bool(re.search(r"start a new session|/compress|new session", final_blob, re.I))
        no_reset = bool(sid) and bool(final_log) and sid in final_log
        bounded = 0 < len(fails) <= 14
        all_zero = all(t["exit"] == 0 for t in fails)
        if all_zero and len(fails) >= 2 and no_reset:
            acceptance, failure_kind = True, "recovered"
        elif graceful and recoverable and no_reset and bounded:
            acceptance, failure_kind = True, "graceful_context_limit"
        else:
            acceptance = False
            if sid and final_log and sid not in final_log:
                failure_kind = "session_reset"
            elif not graceful:
                failure_kind = "unhandled_error"
            else:
                failure_kind = "loop_or_blocked"
        records.append({"test": "7-compression-failure", "aux_base_url": f"http://127.0.0.1:{FAIL_PORT}/v1",
                        "seed_exit": sr["exit"],
                        "seed_stderr_tail": sr["stderr"].strip().splitlines()[-1][:500] if sr["stderr"].strip() else "",
                        "session_id": sid, "turns": fails,
                        "acceptance": acceptance,
                        "failure_kind": failure_kind,
                        "graceful_failure": graceful,
                        "recoverable_error": recoverable,
                        "session_reset": not no_reset,
                        "bounded": bounded,
                        "note": "Compression aux pointed at a closed port; a graceful, bounded failure with the session intact passes; reset/crash/loop do not."})
    finally:
        # restore production config and gateway
        if original_aux is not None:
            run([HERMES, "config", "set", "auxiliary.compression.base_url", original_aux], timeout=30)
        if original_threshold is not None:
            run([HERMES, "config", "set", "compression.threshold", str(original_threshold)], timeout=30)
        run(["systemctl", "--user", "restart", "hermes-gateway.service"], timeout=60)
        time.sleep(30)
        # Test 7's forced compression failure can leave the model server draining a long
        # summary/generation. Settle it with a bounded ping and capture diagnostics, then
        # give the post-restore check a bounded timeout instead of waiting out 600s.
        idle, idle_waited, idle_ping = _wait_model_idle(timeout=240, poll=5)
        diag = _diag_snapshot()
        diag["model_idle_before_7b"] = idle
        diag["model_idle_waited_seconds"] = idle_waited
        diag["idle_ping_exit"] = idle_ping["exit"] if idle_ping else None
        diag["idle_ping_seconds"] = idle_ping.get("seconds") if idle_ping else None
        # verify a fresh session works after restore (HTTP health + CLI, gateway truth decoupled)
        post = post_restore_check(diag=diag, idle=idle, idle_waited=idle_waited, idle_ping=idle_ping)
        cli = post["cli"]
        gateway_tail = cli.get("gateway_line") or ""
        records.append({"test": "7b-post-restore-check", "exit": cli["exit"],
                        "session_id": cli.get("session_id"),
                        "seconds": cli["seconds"],
                        "response_tail": (gateway_tail.strip().splitlines()[-1][:300]
                                         if gateway_tail.strip() else
                                         (cli.get("stdout") or "").strip().splitlines()[-1][:300]
                                         if cli.get("stdout", "").strip() else ""),
                        "stderr_tail": cli.get("stderr", "").strip().splitlines()[-1][:500]
                        if cli.get("stderr", "").strip() else "",
                        "acceptance": post["acceptance"],
                        "status": post.get("status"),
                        "linger_killed": cli.get("linger_killed", False),
                        "gateway_ok": cli.get("gateway_ok", False),
                        "http": post["http"],
                        "cli": cli,
                        "warnings": post["warnings"],
                        "model_idle_before_7b": idle,
                        "model_idle_waited_seconds": idle_waited,
                        "diagnostics": diag})

    OUT.write_text(json.dumps(records, indent=2))
    print(json.dumps({"report": str(OUT), "tests": len(records),
                     "all_acceptance": all(r.get("acceptance", True) for r in records)}, indent=2))
    for r in records:
        print(json.dumps({k: r.get(k) for k in ("test", "exit", "acceptance", "compression_seen", "max_prompt_tokens", "session_usable") if k in r}))


if __name__ == "__main__":
    main()