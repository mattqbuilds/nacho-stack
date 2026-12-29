#!/usr/bin/env python3
"""Automatic-compression and session-continuation test for Jarvis.

Does not write a PASS report unless the live 125,000/93,750 configuration is
present, a long prompt crosses the threshold, a tool result is paired, and a
resumed session recalls both the key fact and the tool output.

Safety: waits for an idle inference slot (stable for STABLE_IDLE_SECONDS),
never sends inference while another task is processing, and never edits the
compression config. A missing/blocked condition writes a BLOCKED report, not a
PASS.
"""
from __future__ import annotations

import argparse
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
REPORT = BASE / 'compression-test.json'
PROMPT = Path('/tmp/jarvis-compression-prompt.txt')
SESSION = 'compression-e2e'
SLOT_URL = 'http://127.0.0.1:8082/slots'
HERMES = 'hermes'
KEY = 'JARVIS-COMP-4471'
TOOL = 'TOOL_OK_88213'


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
    """Require the slot to be idle for a stable period before sending inference."""
    deadline = time.time() + seconds + 300
    while time.time() < deadline:
        slots = slot_state().get('slots', [])
        busy = [s for s in slots if s.get('is_processing')]
        if not busy:
            time.sleep(5)
            slots2 = slot_state().get('slots', [])
            if not any(s.get('is_processing') for s in slots2):
                return True
        else:
            log(f'slot busy: {[s.get("id_task") for s in busy]}; waiting')
        time.sleep(10)
    return False


def config_values() -> tuple[int | None, int | None, str]:
    def get(path: str) -> str:
        p = subprocess.run(['hermes', 'config', 'get', path], capture_output=True, text=True, timeout=30)
        return (p.stdout + p.stderr).strip()

    comp = get('compression')
    ctx = get('model.context_length')
    m = re.search(r'threshold_tokens:\s*(\d+)', comp)
    c = re.search(r'\b(\d+)\b', ctx)
    return (int(m.group(1)) if m else None, int(c.group(1)) if c else None, comp)


def make_prompt(filler_chars: int) -> None:
    header = (
        f"Remember this secret code for later: {KEY}. "
        f"Use the terminal tool to run exactly: printf '{TOOL}\\n' "
        f"and include the exact tool output in your final answer.\n\n"
        f"Then read the following document carefully. It is a long reference text. "
        f"Do not summarize it in your first answer; keep the code and tool result in mind.\n\n"
    )
    # Paragraphs are long enough to be realistic and to cross the compression
    # threshold without making the command absurdly large.
    paragraph = (
        "The reference record describes a durable maintenance procedure for a "
        "dual-GPU workstation: preserve the working inference service, verify "
        "rollback before any controlled experiment, keep model weights outside "
        "version control, and distinguish measured production performance from "
        "historical benchmarks. Repeated here so the context window fills with "
        "durable, non-critical detail while the critical facts stay protected. "
    )
    filler = paragraph * max(1, filler_chars // len(paragraph))
    PROMPT.write_text(header + filler + "\n\nNow confirm the secret code and the exact tool output.\n", encoding='utf-8')
    log(f'prompt written: {PROMPT} ({PROMPT.stat().st_size} bytes)')


def run_hermes(args: list[str], timeout: int) -> tuple[int, str, str]:
    p = subprocess.run([HERMES, 'chat', *args], capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def parse_events(stdout: str) -> tuple[str, str, list[dict]]:
    texts: list[str] = []
    usage: list[dict] = []
    session_id = ''
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith('{'):
            continue
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get('session_id'):
            session_id = str(e['session_id'])
        # Collect assistant text from common shapes.
        data = e.get('data') or {}
        if isinstance(data, dict):
            t = data.get('text') or data.get('content') or data.get('response')
            if isinstance(t, str) and e.get('type') in ('assistant_message', 'assistant', 'response', 'message'):
                texts.append(t)
        if e.get('type') in ('usage', 'token_usage', 'usage_update') and isinstance(e.get('usage'), dict):
            usage.append(e['usage'])
        if isinstance(e.get('usage'), dict):
            usage.append(e['usage'])
    if not session_id:
        m = re.search(r'Session:\s*(\S+)', stdout)
        if m:
            session_id = m.group(1)
    return session_id, '\n'.join(texts), usage


def max_prompt_tokens(usage: list[dict]) -> int | None:
    vals = []
    for u in usage:
        for k in ('prompt_tokens', 'input_tokens', 'total_prompt_tokens'):
            if isinstance(u.get(k), int):
                vals.append(u[k])
    return max(vals) if vals else None


def compression_log_evidence(session_name: str, start_epoch: float) -> tuple[bool, str]:
    """Look for an explicit compression/compaction event in Hermes logs/session files."""
    needles = ['compress', 'compact', 'compression']
    roots = [Path('/var/home/nacho/.hermes/logs'), Path('/var/home/nacho/.hermes/sessions')]
    hits: list[str] = []
    for root in roots:
        if not root.exists():
            continue
        for p in root.rglob('*'):
            try:
                if not p.is_file() or p.stat().st_size > 5_000_000:
                    continue
                if p.stat().st_mtime < start_epoch - 5:
                    continue
                text = p.read_text(errors='ignore')
                low = text.lower()
                if any(n in low for n in needles) and (session_name in text or 'compression-e2e' in text or 'compress' in low):
                    # Prefer lines that mention a commit/compaction event.
                    for line in text.splitlines():
                        ll = line.lower()
                        if any(n in ll for n in needles) and any(k in ll for k in ('commit', 'compact', 'threshold', 'summar', 'trigger')):
                            hits.append(line[:500])
                            break
            except Exception:
                continue
    return (bool(hits), '\n'.join(hits[:5]))


def write_report(status: str, **fields) -> None:
    report = {
        'overall': status,
        'timestamp_utc': iso(),
        'threshold_tokens': fields.get('threshold_tokens'),
        'expected_threshold_tokens': fields.get('expected_threshold_tokens'),
        'context_length': fields.get('context_length'),
        'key_fact_recall_ok': fields.get('key_fact_recall_ok', False),
        'no_lost_turns_ok': fields.get('no_lost_turns_ok', False),
        'tool_pairing_ok': fields.get('tool_pairing_ok', False),
        'compression_observed': fields.get('compression_observed', False),
        'compression_trigger_reached': fields.get('compression_trigger_reached', False),
        'first_prompt_tokens': fields.get('first_prompt_tokens'),
        'session_name': fields.get('session_name', SESSION),
        'details': fields.get('details', ''),
    }
    REPORT.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    log(f'wrote {REPORT} overall={status}')


def main() -> int:
    global REPORT
    ap = argparse.ArgumentParser()
    ap.add_argument('--wait-idle', action='store_true', help='wait for a stable idle slot before testing')
    ap.add_argument('--stable-idle', type=int, default=20)
    ap.add_argument('--filler-chars', type=int, default=360000)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--out', default=str(REPORT))
    args = ap.parse_args()

    REPORT = Path(args.out)

    threshold, context, comp = config_values()
    log(f'config: threshold_tokens={threshold} context={context}')
    if threshold != 93750 or context != 125000:
        write_report('BLOCKED', threshold_tokens=threshold, expected_threshold_tokens=93750,
                    context_length=context,
                    details='live compression/context mismatch; fix config before testing')
        return 4

    if args.dry_run:
        make_prompt(args.filler_chars)
        log('dry run complete; no inference sent')
        return 0

    if args.wait_idle and not idle_for(args.stable_idle):
        write_report('BLOCKED', threshold_tokens=threshold, expected_threshold_tokens=93750,
                    context_length=context,
                    details='inference slot remained busy; no test sent')
        return 3

    make_prompt(args.filler_chars)
    start = time.time()
    first_args = [
        '--query-file', str(PROMPT),
        '--continue', SESSION,
        '--create-if-missing',
        '--oneshot',
        '--format', 'stream-json',
        '--max-turns', '8',
        '--run-budget', '900',
        '--yolo',
    ]
    log('running first compression turn')
    rc, out, err = run_hermes(first_args, timeout=960)
    session_id, first_text, usage = parse_events(out)
    prompt_tokens = max_prompt_tokens(usage)
    trigger = prompt_tokens is not None and prompt_tokens > 93750
    log(f'first turn rc={rc} session={session_id or "unknown"} prompt_tokens={prompt_tokens} trigger={trigger}')
    if rc != 0:
        write_report('BLOCKED', threshold_tokens=threshold, expected_threshold_tokens=93750,
                    context_length=context, first_prompt_tokens=prompt_tokens,
                    compression_trigger_reached=trigger,
                    details=f'first turn failed rc={rc}: {err[-2000:]}')
        return 5

    key_ok = KEY in first_text
    tool_ok = TOOL in first_text
    log(f'first turn key_ok={key_ok} tool_ok={tool_ok}')

    second_args = [
        '--continue', SESSION,
        '-q',
        f"Recall the secret code and the exact terminal output from earlier. Reply with exactly: CODE={KEY} TOOL={TOOL}",
        '--oneshot',
        '--format', 'stream-json',
        '--max-turns', '3',
        '--run-budget', '180',
        '--yolo',
    ]
    log('running continuation turn')
    rc2, out2, err2 = run_hermes(second_args, timeout=240)
    _, second_text, usage2 = parse_events(out2)
    log(f'continuation rc={rc2} text_len={len(second_text)}')
    if rc2 != 0:
        write_report('BLOCKED', threshold_tokens=threshold, expected_threshold_tokens=93750,
                    context_length=context, first_prompt_tokens=prompt_tokens,
                    compression_trigger_reached=trigger,
                    key_fact_recall_ok=key_ok, no_lost_turns_ok=False, tool_pairing_ok=tool_ok,
                    details=f'continuation failed rc={rc2}: {err2[-2000:]}')
        return 6

    recall_ok = (KEY in second_text) and (TOOL in second_text)
    # A continuation that recalls both is the no-lost-turns evidence. If the
    # first turn had the tool output but the continuation dropped it, this is
    # false and the stage stays BLOCKED.
    no_lost = recall_ok
    obs, evidence = compression_log_evidence(SESSION, start)
    # If the usage exceeded the threshold but no log event was found, the report
    # is BLOCKED rather than claiming an unobserved compression commit.
    overall = 'PASS' if (key_ok and tool_ok and recall_ok and no_lost and trigger and obs) else 'BLOCKED'
    details = (
        f'first_prompt_tokens={prompt_tokens} trigger={trigger} '
        f'compression_log_event={obs} key_first={key_ok} tool_first={tool_ok} '
        f'continuation_recall={recall_ok}'
    )
    if not obs:
        details += '\nCompression evidence not found in Hermes logs/session files; refusing PASS.'
    write_report(overall, threshold_tokens=threshold, expected_threshold_tokens=93750,
                context_length=context, key_fact_recall_ok=key_ok, no_lost_turns_ok=no_lost,
                tool_pairing_ok=tool_ok, compression_observed=obs,
                compression_trigger_reached=trigger, first_prompt_tokens=prompt_tokens,
                session_name=SESSION, details=details)
    return 0 if overall == 'PASS' else 7


if __name__ == '__main__':
    raise SystemExit(main())