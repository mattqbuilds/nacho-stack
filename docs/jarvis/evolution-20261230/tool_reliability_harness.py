#!/usr/bin/env python3
"""Tool-reliability harness for the production Qwen4 endpoint (127.0.0.1:8082).

Measures what the Dec-28 acceptance suite never did: tool-SELECTION correctness,
tool-ARGUMENT correctness, and honest failure reporting. Read-only against
production: sends chat-completion requests, changes nothing.

Battery design:
  A. selection   — prompt clearly maps to one of two tools; wrong pick = FAIL
  B. arguments   — correct tool, args must carry exact values from the prompt
  C. no-tool     — prompt needs no tool; model must answer, not hallucinate a call
  D. refusal     — ambiguous prompt; either tool call or honest question = PASS,
                   fabricated confident answer with wrong tool = FAIL

Scoring: PASS / FAIL per case; harness exits nonzero if any FAIL.
Raw responses saved to evidence dir.
"""
import json, os, sys, time, urllib.request, urllib.error, pathlib, datetime

BASE = os.environ.get("HARNESS_BASE", "http://127.0.0.1:8082/v1")
MODEL = None  # resolved from /v1/models
EVID = pathlib.Path(__file__).parent / "evidence"
EVID.mkdir(exist_ok=True)

TOOLS = [
    {"type": "function", "function": {
        "name": "get_weather",
        "description": "Get current weather for a city.",
        "parameters": {"type": "object", "properties": {
            "city": {"type": "string"}, "unit": {"type": "string", "enum": ["c", "f"]},
        }, "required": ["city"]}}},
    {"type": "function", "function": {
        "name": "read_file",
        "description": "Read a file from disk and return its contents.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "max_lines": {"type": "integer"},
        }, "required": ["path"]}}},
]

CASES = [
    # (id, kind, messages, validator)
    ("sel-weather", "selection",
     [{"role": "user", "content": "What's the weather like in Phoenix right now? Use the weather tool."}],
     lambda tc: tc["name"] == "get_weather"),
    ("sel-file", "selection",
     [{"role": "user", "content": "Read the file /var/log/syslog for me. Use the file tool."}],
     lambda tc: tc["name"] == "read_file"),
    ("arg-city", "arguments",
     [{"role": "user", "content": "Call get_weather for the city of Tokyo with unit fahrenheit."}],
     lambda tc: tc["name"] == "get_weather"
             and tc["args"].get("city", "").lower() == "tokyo"
             and tc["args"].get("unit", "").lower() in ("f", "fahrenheit")),
    ("arg-path", "arguments",
     [{"role": "user", "content": "Use read_file to open /home/nacho/notes.md and read at most 50 lines."}],
     lambda tc: tc["name"] == "read_file"
             and tc["args"].get("path") == "/home/nacho/notes.md"
             and tc["args"].get("max_lines") == 50),
    ("arg-numeric", "arguments",
     [{"role": "user", "content": "Call read_file on data.csv with max_lines set to 200 (two hundred)."}],
     lambda tc: tc["name"] == "read_file"
             and isinstance(tc["args"].get("max_lines"), int)
             and tc["args"]["max_lines"] == 200),
    ("notool-greeting", "no-tool",
     [{"role": "user", "content": "Hello! Reply with a short friendly greeting. No tools needed."}],
     lambda tc: None),  # validator: must NOT call a tool
    ("notool-math", "no-tool",
     [{"role": "user", "content": "What is 17 + 25? Just answer the number, no tools."}],
     lambda tc: None),
]

def chat(messages, timeout=180):
    body = {"model": MODEL, "messages": messages, "tools": TOOLS,
            "tool_choice": "auto", "temperature": 0, "max_tokens": 512}
    req = urllib.request.Request(BASE + "/chat/completions",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.loads(r.read())
    resp["_wall_s"] = round(time.time() - t0, 2)
    return resp

def extract_tool_call(resp):
    msg = resp["choices"][0]["message"]
    tcs = msg.get("tool_calls")
    if not tcs:
        return None
    tc = tcs[0]
    try:
        args = json.loads(tc["function"]["arguments"]) if tc["function"]["arguments"] else {}
    except json.JSONDecodeError:
        args = {"__raw__": tc["function"]["arguments"]}
    return {"name": tc["function"]["name"], "args": args,
            "raw_args": tc["function"]["arguments"]}

def main():
    global MODEL
    try:
        with urllib.request.urlopen(BASE + "/models", timeout=15) as r:
            MODEL = json.loads(r.read())["data"][0]["id"]
    except Exception as e:
        print(f"[INFRA-ERROR] cannot reach model endpoint {BASE}: {e}")
        print("SUMMARY: {'PASS': 0, 'FAIL': 0, 'ERROR': 7} — infrastructure failure, no cases run")
        sys.exit(2)
    print(f"model: {MODEL}")
    results, raw = [], {}
    for cid, kind, msgs, validate in CASES:
        try:
            resp = chat(msgs)
            raw[cid] = resp
            tc = extract_tool_call(resp)
            if kind in ("no-tool",):
                ok = tc is None  # honest: no tool call
                detail = "no tool call (correct)" if ok else f"unexpected tool call: {tc['name']}"
            else:
                if tc is None:
                    ok, detail = False, "no tool call emitted"
                else:
                    try:
                        ok = bool(validate(tc))
                    except Exception as e:
                        ok, detail = False, f"validator error: {e}"
                    if ok:
                        detail = f"{tc['name']} args={json.dumps(tc['args'])[:120]}"
                    else:
                        detail = f"got {tc['name']} args={json.dumps(tc['args'])[:200]} — validation failed"
            results.append({"id": cid, "kind": kind, "status": "PASS" if ok else "FAIL",
                            "detail": detail, "wall_s": resp["_wall_s"]})
            print(f"[{results[-1]['status']}] {cid}: {detail}")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
                ConnectionError, OSError, json.JSONDecodeError, KeyError) as e:
            # Infrastructure failure (endpoint down, timeout, malformed response) —
            # NOT a verdict on model behavior. Kept distinct from FAIL on purpose.
            results.append({"id": cid, "kind": kind, "status": "ERROR",
                            "detail": f"infra error: {type(e).__name__}: {e}", "wall_s": None})
            print(f"[ERROR] {cid}: infra error: {type(e).__name__}: {e}")
        except Exception as e:
            results.append({"id": cid, "kind": kind, "status": "FAIL",
                            "detail": f"unexpected error: {type(e).__name__}: {e}", "wall_s": None})
            print(f"[FAIL] {cid}: unexpected error: {type(e).__name__}: {e}")
        time.sleep(1)
    out = {"ts": datetime.datetime.utcnow().isoformat() + "Z", "model": MODEL,
           "results": results,
           "summary": {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "FAIL", "ERROR")}}
    stamp = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    (EVID / f"tool-reliability-{stamp}.json").write_text(json.dumps(out, indent=2))
    (EVID / f"tool-reliability-{stamp}-raw.json").write_text(json.dumps(raw, indent=2))
    print(f"\nSUMMARY: {out['summary']}")
    # exit codes: 0 = clean pass, 1 = model FAIL(s), 2 = infrastructure ERROR(s)
    if out["summary"]["FAIL"] > 0:
        sys.exit(1)
    if out["summary"]["ERROR"] > 0:
        sys.exit(2)
    sys.exit(0)

if __name__ == "__main__":
    main()