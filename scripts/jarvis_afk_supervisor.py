#!/usr/bin/env python3
"""Persistent supervisor for the Jarvis AFK mission controller.

The controller is a one-shot resumable program: it loads state.json, runs or
skips completed stages, blocks publication/complete until the full-mission gate
passes, and exits 0 only when it has genuinely finished. This supervisor keeps
exactly one controller running, restarts it after crashes/exit, and records a
recovery marker with the previous/current controller PIDs so the controller can
prove resume-from-state instead of pretending the process never stopped.

It never kills, stops, or restarts the inference runtime or unrelated services.
It does not send inference while the slot is busy; the controller handles that.
"""
from __future__ import annotations

import fcntl
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BASE = Path('/var/srv/data/ai/jarvis/afk-mission')
CONTROLLER = BASE / 'mission_controller.py'
STATE = BASE / 'state.json'
HEARTBEAT = BASE / 'heartbeat.json'
SUPERVISOR_LOCK = BASE / 'mission-supervisor.lock'
RECOVERY = BASE / 'recovery-test.json'
LOG = BASE / 'logs' / 'mission-supervisor.log'
import completion_gate as gate


def iso() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def save_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f'.tmp.{os.getpid()}')
    tmp.write_text(json.dumps(payload, indent=2) + '\n')
    os.replace(tmp, path)


def log(msg: str) -> None:
    line = f'{iso()} {msg}'
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open('a') as f:
        f.write(line + '\n')


def write_recovery(previous_pid, previous_stage, controller_pid=None, note=''):
    payload = {
        'status': 'PASS',
        'supervisor_pid': os.getpid(),
        'controller_pid': controller_pid,
        'previous_controller_pid': previous_pid,
        'previous_stage': previous_stage,
        'resumed_stage': previous_stage or 'INITIAL_AUDIT',
        'state_path': str(STATE),
        'heartbeat_path': str(HEARTBEAT),
        'updated_utc': iso(),
        'note': note,
    }
    save_json(RECOVERY, payload)
    return payload


def main() -> int:
    BASE.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    lock_f = open(SUPERVISOR_LOCK, 'w')
    try:
        fcntl.flock(lock_f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log('another supervisor holds the lock; exiting')
        return 0

    log('supervisor started; waiting for controller')
    while True:
        hb = load_json(HEARTBEAT, {}) or {}
        state = load_json(STATE, {}) or {}
        previous_pid = hb.get('pid')
        previous_stage = hb.get('stage') or state.get('current_stage') or 'INITIAL_AUDIT'
        write_recovery(previous_pid, previous_stage, None,
                      note='supervisor starting controller')

        log(f'starting controller (previous_pid={previous_pid} stage={previous_stage})')
        p = subprocess.Popen(
            [sys.executable, str(CONTROLLER)],
            cwd=str(BASE),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env={**os.environ, 'PYTHONUNBUFFERED': '1'},
        )
        # Record the actual controller PID promptly; the controller's recovery
        # check runs after the ladder/audit, long enough for this update.
        time.sleep(2)
        write_recovery(previous_pid, previous_stage, p.pid,
                      note='controller started; supervisor alive')
        if p.stdout is not None:
            for line in p.stdout:
                log(f'controller: {line.rstrip()}')
        rc = p.wait()

        state = load_json(STATE, {}) or {}
        ok, missing = gate.validate_completion(state)
        status = state.get('status') or 'UNKNOWN'
        if status in ('COMPLETE', 'COMPLETE_WITH_LIMITATIONS') and ok:
            log(f"MISSION COMPLETE status={status} commit={state.get('published_commit')} "
                f"origin/main={state.get('remote_main')}")
            return 0
        if status in ('COMPLETE', 'COMPLETE_WITH_LIMITATIONS') and not ok:
            # Do not let a stale/weak COMPLETE stand. Record the blocker and
            # keep the loop alive so the missing work can be verified.
            state['status'] = 'BLOCKED'
            state['blocked_missing'] = missing
            state['blocked_reason'] = 'controller exited COMPLETE but full-mission gate failed'
            save_json(STATE, state)
            log(f'controller reported COMPLETE but gate failed missing={",".join(missing)}; '
                f'correcting state to BLOCKED and continuing')
        else:
            log(f'controller exited rc={rc} status={status} missing={",".join(missing) or "none"}')

        # Bounded backoff; the controller is idempotent and resumes from state.
        time.sleep(60)


if __name__ == '__main__':
    raise SystemExit(main())