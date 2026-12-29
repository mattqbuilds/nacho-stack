#!/usr/bin/env python3
"""Jarvis E2E: delegation, task execution, and computer-use.

The required task-execution executor is Agent Zero on :5080. Its model preset
currently points at host.docker.internal:8082, which resolves to 169.254.1.2;
the live q4xl server is bound to 127.0.0.1:8082 via pasta, so Agent Zero gets
connection refused. That is recorded as BLOCKED, not replaced by a Hermes-only
substitute. Hermes delegation/computer-use are tested separately as independent
orchestrator checks.

Safety: waits for a stable idle slot before Hermes inference; never sends while
another task is processing. Writes BLOCKED when the Agent Zero path is broken.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path('/var/srv/data/ai/jarvis/afk-mission')
REPORT = BASE / 'e2e-report.json'
A0 = '/var/home/nacho/.local/bin/a0'
SLOT_URL = 'http://127.0.0.1:8082/slots'
HERMES = 'hermes'
WORK = Path('/tmp/hermes-e2e')


def iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def log(msg: str) -> None:
    print(f'{iso()} {msg}', flush=True)


def slot_state() -> dict:
    try:
        with urllib.request.urlopen(SLOT_URL, timeout=5) as r:
            data = json.load(r)
        if isinstance(data, list):
            return {'slots': data}
        return data
    except Exception as e:
        return {'error': str(e), 'slots': []}


def idle_for(seconds: int) -> bool:
    deadline = time.time() + seconds + 600
    while time.time() < deadline:
        slots = slot_state().get('slots', [])
        if not any(s.get('is_processing') for s in slots):
            time.sleep(5)
            if not any(s.get('is_processing') for s in slot_state().get('slots', [])):
                return True
        else:
            log(f'slot busy: {[s.get("id_task") for s in slots if s.get("is_processing")]}; waiting')
        time.sleep(10)
    return False


def run_hermes(prompt: str, timeout: int = 360) -> tuple[int, str, str, list[dict]]:
    p = subprocess.run(
        [HERMES, 'chat', '-q', prompt, '--oneshot', '--format', 'stream-json',
         '--max-turns', '6', '--run-budget', '300', '--yolo'],
        capture_output=True, text=True, timeout=timeout,
    )
    events: list[dict] = []
    for line in p.stdout.splitlines():
        line = line.strip()
        if line.startswith('{'):
            try:
                events.append(json.loads(line))
            except Exception:
                pass
    return p.returncode, p.stdout, p.stderr, events


def text_from_events(events: list[dict]) -> str:
    parts: list[str] = []
    for e in events:
        data = e.get('data') or {}
        if isinstance(data, dict):
            for k in ('text', 'content', 'response'):
                v = data.get(k)
                if isinstance(v, str):
                    parts.append(v)
        if isinstance(e.get('text'), str):
            parts.append(e['text'])
    return '\n'.join(parts)


def tool_names(events: list[dict]) -> set[str]:
    names: set[str] = set()
    for e in events:
        for k, v in e.items():
            if k in ('tool_name', 'tool', 'name') and isinstance(v, str):
                names.add(v)
            if k == 'data' and isinstance(v, dict):
                for k2, v2 in v.items():
                    if k2 in ('tool_name', 'tool', 'name') and isinstance(v2, str):
                        names.add(v2)
    return names


def run_agent_zero_task() -> dict:
    """Real Agent Zero task-executor check. Expected to be BLOCKED by the endpoint."""
    WORK.mkdir(parents=True, exist_ok=True)
    prompt = (
        "Create /tmp/a0-e2e/hello.txt containing exactly: jarvis-e2e-ok\n"
        "Run sha256sum on it. Return JSON with keys file, content, sha256, status."
    )
    try:
        p = subprocess.run(
            ['env', '-u', 'PYTHONPATH', A0, '--host', 'http://127.0.0.1:5080',
             'headless', '--new-chat', '--workspace', '/tmp/a0-e2e',
             '--output', 'jsonl', '--print', prompt],
            capture_output=True, text=True, timeout=180,
        )
        ok = p.returncode == 0 and 'AGENT_ERROR' not in p.stderr and 'Connection refused' not in p.stderr
        return {
            'status': 'PASS' if ok else 'BLOCKED',
            'exit': p.returncode,
            'detail': (p.stderr or p.stdout)[-2000:],
        }
    except Exception as e:
        return {'status': 'BLOCKED', 'detail': f'{type(e).__name__}: {e}'}


def test_delegation() -> dict:
    prompt = (
        "Use the delegate_task tool to spawn a subagent that computes 17*23 and returns the exact result. "
        "Do not compute it yourself in the parent. Then reply with exactly the numeric result."
    )
    rc, out, err, events = run_hermes(prompt, timeout=360)
    text = text_from_events(events)
    tools = tool_names(events)
    delegated = 'delegate_task' in tools
    result_ok = re.search(r'\b391\b', text) is not None
    log(f'delegation rc={rc} delegated={delegated} result_ok={result_ok} tools={sorted(tools)}')
    return {
        'status': 'PASS' if rc == 0 and delegated and result_ok else 'BLOCKED',
        'exit': rc,
        'delegated': delegated,
        'result_ok': result_ok,
        'tools': sorted(tools),
        'detail': (text[-1000:] + '\n' + err[-1000:])[-3000:],
    }


def test_task_execution_hermes() -> dict:
    """Informational Hermes terminal-path check; the required executor is Agent Zero."""
    WORK.mkdir(parents=True, exist_ok=True)
    target = WORK / 'hello.txt'
    if target.exists():
        target.unlink()
    prompt = (
        f"Create {target} with exactly the text jarvis-e2e-ok and no trailing newline. "
        f"Run sha256sum on it. Reply with the checksum and the exact content."
    )
    rc, out, err, events = run_hermes(prompt, timeout=360)
    text = text_from_events(events)
    tools = tool_names(events)
    content_ok = target.exists() and target.read_text(errors='ignore') == 'jarvis-e2e-ok'
    checksum = subprocess.run(['sha256sum', str(target)], capture_output=True, text=True).stdout.split()[0] if target.exists() else ''
    log(f'hermes task rc={rc} file={content_ok} checksum={checksum[:16]} tools={sorted(tools)}')
    return {
        'status': 'PASS' if rc == 0 and content_ok else 'BLOCKED',
        'exit': rc,
        'file_ok': content_ok,
        'sha256': checksum,
        'tools': sorted(tools),
        'detail': (text[-1000:] + '\n' + err[-1000:])[-3000:],
    }


def test_computer_use() -> dict:
    prompt = (
        "Use the computer-use tool to take a screenshot of the current screen. "
        "Do not click, type, or change any setting. Reply with the screenshot path and its pixel dimensions."
    )
    rc, out, err, events = run_hermes(prompt, timeout=360)
    text = text_from_events(events)
    tools = tool_names(events)
    computer_tool = any('computer' in t.lower() or 'screen' in t.lower() or 'screenshot' in t.lower() for t in tools)
    paths = re.findall(r'(/[^\s`"\']+\.(?:png|jpg|jpeg|webp))', text, flags=re.I)
    dims = re.findall(r'(\d{2,5})\s*[xX]\s*(\d{2,5})', text)
    file_ok = any(Path(p).exists() for p in paths)
    log(f'computer-use rc={rc} tool={computer_tool} paths={paths[:3]} dims={dims[:2]} file_ok={file_ok}')
    return {
        'status': 'PASS' if rc == 0 and computer_tool and file_ok and dims else 'BLOCKED',
        'exit': rc,
        'computer_tool': computer_tool,
        'paths': paths[:5],
        'dimensions': dims[:2],
        'file_ok': file_ok,
        'tools': sorted(tools),
        'detail': (text[-1000:] + '\n' + err[-1000:])[-3000:],
    }


def write_report(**fields) -> None:
    report = {
        'overall': fields.get('overall', 'BLOCKED'),
        'timestamp_utc': iso(),
        'stages': fields.get('stages', {}),
        'tests': fields.get('tests', {}),
        'agent_zero_endpoint': fields.get('agent_zero_endpoint', 'BLOCKED'),
        'agent_zero_task_execution': fields.get('agent_zero_task_execution', 'BLOCKED'),
        'hermes_task_execution': fields.get('hermes_task_execution', 'BLOCKED'),
        'details': fields.get('details', ''),
    }
    REPORT.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    log(f'wrote {REPORT} overall={report["overall"]}')


def main() -> int:
    if '--agent-zero-only' in sys.argv:
        az = run_agent_zero_task()
        log(f'agent zero task execution: {az["status"]}')
        write_report(
            overall='BLOCKED',
            stages={'delegation': 'BLOCKED', 'task_execution': 'BLOCKED', 'computer_use': 'BLOCKED'},
            tests={'agent_zero_task_execution': az},
            agent_zero_endpoint='BLOCKED' if az['status'] != 'PASS' else 'PASS',
            agent_zero_task_execution=az['status'],
            hermes_task_execution='BLOCKED',
            details='Agent Zero-only check; no inference sent. The required task executor is blocked by its model endpoint; delegation/computer-use were not run in this partial pass.',
        )
        return 0 if az['status'] == 'PASS' else 7

    if not idle_for(30):
        write_report(overall='BLOCKED', details='inference slot remained busy; no E2E test sent')
        return 3

    az = run_agent_zero_task()
    log(f'agent zero task execution: {az["status"]}')
    delegation = test_delegation()
    hermes_task = test_task_execution_hermes()
    computer = test_computer_use()

    stages = {
        'delegation': delegation['status'],
        'task_execution': 'BLOCKED' if az['status'] != 'PASS' else 'PASS',
        'computer_use': computer['status'],
    }
    overall = 'PASS' if all(s == 'PASS' for s in stages.values()) else 'BLOCKED'
    details = (
        f"agent_zero={az['status']} delegation={delegation['status']} "
        f"hermes_task={hermes_task['status']} computer_use={computer['status']}. "
        f"Agent Zero endpoint is the required task-executor path; a Hermes-only "
        f"task execution is informational and does not replace it."
    )
    write_report(
        overall=overall,
        stages=stages,
        tests={
            'delegation': delegation,
            'agent_zero_task_execution': az,
            'hermes_task_execution': hermes_task,
            'computer_use': computer,
        },
        agent_zero_endpoint='BLOCKED' if az['status'] != 'PASS' else 'PASS',
        agent_zero_task_execution=az['status'],
        hermes_task_execution=hermes_task['status'],
        details=details,
    )
    return 0 if overall == 'PASS' else 7


if __name__ == '__main__':
    raise SystemExit(main())