#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify.py — read-only verifier for the self-improving loop.

Grades an agent prompt against an answer key (JSONL) via the local Strata
endpoint and writes a report (JSON + Markdown).

HARD RULE: this script never modifies the agent file or the answer key.
It opens both read-only. Its only writes are the report files.

Usage:
  python verify.py --agent agent.md --key answer_key.jsonl --report report.json

Exit codes: 0 = all cases pass, 1 = one or more failures, 2 = runtime error.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_BASE_URL = "http://127.0.0.1:8080/v1"
DEFAULT_MODEL = "qwen4-35b-a3b-ud-iq4_xs"
GENERATOR_MAX_TOKENS = 1024
JUDGE_MAX_TOKENS = 1024
TIMEOUT_S = 300

JUDGE_SYSTEM = "You are a strict grader. Reply with a single JSON object and nothing else."


def chat(base_url: str, model: str, messages: list, max_tokens: int, temperature: float) -> str:
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            data = json.load(resp)
    except (urllib.error.URLError, OSError) as exc:
        raise SystemExit(f"[verify] cannot reach endpoint at {base_url}: {exc}")
    try:
        return data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError):
        raise SystemExit(f"[verify] unexpected endpoint reply: {str(data)[:200]}")


def load_key(path: Path) -> list:
    cases = []
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"[verify] {path}:{lineno}: invalid JSON: {exc}")
        if "id" not in obj or "input" not in obj:
            raise SystemExit(f"[verify] {path}:{lineno}: each case needs 'id' and 'input'")
        obj.setdefault("expected", "")
        obj.setdefault("checks", [])
        cases.append(obj)
    if not cases:
        raise SystemExit(f"[verify] no cases found in {path}")
    return cases


def run_deterministic(check: dict, output: str) -> tuple:
    ctype = check.get("type", "")
    value = str(check.get("value", ""))
    if ctype == "contains":
        return value.lower() in output.lower(), f"contains '{value}'"
    if ctype == "not_contains":
        return value.lower() not in output.lower(), f"not_contains '{value}'"
    if ctype == "regex":
        return re.search(value, output, re.MULTILINE | re.IGNORECASE) is not None, f"regex /{value}/"
    if ctype == "exact":
        return output.strip() == value.strip(), "exact match"
    return False, f"unknown check type '{ctype}'"


def parse_judge(raw: str):
    text = raw.strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group(0))
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    return None


def run_rubric(base_url: str, model: str, case: dict, check: dict, output: str) -> tuple:
    messages = [
        {"role": "system", "content": JUDGE_SYSTEM},
        {"role": "user", "content": (
            "Grade the ACTUAL response against the RUBRIC below.\n\n"
            f"INPUT:\n{case['input']}\n\n"
            f"REFERENCE ANSWER:\n{case.get('expected') or '(none)'}\n\n"
            f"RUBRIC:\n{check.get('value', '')}\n\n"
            f"ACTUAL RESPONSE:\n{output}\n\n"
            'Reply with JSON only: {"pass": true, "reason": "<one short sentence>"}'
        )},
    ]
    raw = chat(base_url, model, messages, JUDGE_MAX_TOKENS, 0.0)
    obj = parse_judge(raw)
    if obj is None or "pass" not in obj:
        return False, "judge reply unparseable: " + raw.strip()[:140].replace("\n", " ")
    return bool(obj["pass"]), str(obj.get("reason", ""))[:200]


def grade(agent_path: Path, key_path: Path, base_url: str = DEFAULT_BASE_URL,
           model: str = DEFAULT_MODEL) -> dict:
    agent_text = agent_path.read_text(encoding="utf-8")
    cases = load_key(key_path)
    results = []
    print(f"[verify] grading {len(cases)} case(s) against {agent_path.name}", flush=True)
    for case in cases:
        messages = [
            {"role": "system", "content": agent_text},
            {"role": "user", "content": str(case["input"])},
        ]
        output = chat(base_url, model, messages, GENERATOR_MAX_TOKENS, 0.3)
        case_result = {
            "id": case["id"],
            "input": case["input"],
            "expected": case.get("expected", ""),
            "output": output.strip(),
            "checks": [],
        }
        all_ok = True
        for check in case.get("checks", []):
            if check.get("type") == "rubric":
                ok, reason = run_rubric(base_url, model, case, check, output)
            else:
                ok, reason = run_deterministic(check, output)
            case_result["checks"].append({"type": check.get("type"), "pass": ok, "detail": reason})
            all_ok = all_ok and ok
        case_result["pass"] = all_ok
        results.append(case_result)
        print(f"  [{'PASS' if all_ok else 'FAIL'}] {case['id']}", flush=True)
    passed = sum(1 for r in results if r["pass"])
    total = len(results)
    return {
        "agent": str(agent_path),
        "key": str(key_path),
        "base_url": base_url,
        "model": model,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "passed": passed,
        "total": total,
        "score": round(100.0 * passed / total, 1),
        "all_pass": passed == total,
        "cases": results,
    }


def render_markdown(report: dict) -> str:
    lines = [
        "# Verify report",
        "",
        f"- agent: `{report['agent']}`",
        f"- key: `{report['key']}`",
        f"- model: `{report['model']}` @ `{report['base_url']}`",
        f"- time: {report['timestamp']}",
        f"- score: **{report['passed']}/{report['total']}** ({report['score']}%)",
        "",
        "| case | verdict | checks |",
        "|---|---|---|",
    ]
    for case in report["cases"]:
        verdict = "PASS" if case["pass"] else "FAIL"
        checks = "; ".join(
            f"{c['type']}: {'ok' if c['pass'] else 'FAIL'} ({c['detail']})" for c in case["checks"]
        )
        lines.append(f"| {case['id']} | {verdict} | {checks} |")
    fails = [c for c in report["cases"] if not c["pass"]]
    if fails:
        lines += ["", "## Failures", ""]
        for case in fails:
            lines.append(f"### {case['id']}")
            lines.append(f"- input: {case['input']}")
            lines.append(f"- output: {case['output']}")
            for c in case["checks"]:
                if not c["pass"]:
                    lines.append(f"- failed check: {c['type']} — {c['detail']}")
            lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Read-only verifier: grade an agent prompt against an answer key.")
    ap.add_argument("--agent", required=True, help="agent prompt file (read-only)")
    ap.add_argument("--key", required=True, help="answer key JSONL (read-only)")
    ap.add_argument("--report", required=True, help="output path for report JSON (.md written alongside)")
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args()

    agent_path = Path(args.agent)
    key_path = Path(args.key)
    for p in (agent_path, key_path):
        if not p.is_file():
            print(f"[verify] missing file: {p}", file=sys.stderr)
            return 2

    report = grade(agent_path, key_path, args.base_url, args.model)

    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path = report_path.with_suffix(".md")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    print(f"[verify] score {report['passed']}/{report['total']} ({report['score']}%) -> {report_path}")
    print(f"[verify] markdown report -> {md_path}")
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())