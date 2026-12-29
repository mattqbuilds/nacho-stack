#!/usr/bin/env python3
"""Full-mission completion gate for the Jarvis AFK controller.

The controller may finish an acceptance report or publish a commit, but it must
not treat the mission as COMPLETE unless every required implementation stage has
a PASS record. This module is the single source of the required-stage list and
the evidence checks used by both the controller and the supervisor.

Stages that are intentionally not passable by a report alone:
  JARVIS_DELEGATION, JARVIS_TASK_EXECUTION, JARVIS_COMPUTER_USE,
  COMPRESSION, RECOVERY, BOOT_PERSISTENCE, SOAK.

The controller must not publish while any of these is PENDING, BLOCKED, or
FAILED. A missing report is a PENDING stage, not a PASS.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from pathlib import Path

BASE = Path('/var/srv/data/ai/jarvis/afk-mission')
REQUIRED = [
    'JARVIS_DELEGATION',
    'JARVIS_TASK_EXECUTION',
    'JARVIS_COMPUTER_USE',
    'COMPRESSION',
    'RECOVERY',
    'BOOT_PERSISTENCE',
    'SOAK',
    'JARVIS_ACCEPTANCE',
    'DOCS_PUBLISH',
]


def _load(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _sh(cmd, timeout: int = 20) -> str:
    if isinstance(cmd, str):
        cmd = shlex.split(cmd)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (p.stdout + p.stderr).strip()
    except Exception as e:
        return f'ERROR {e}'


def status(state: dict, name: str) -> str:
    return (state.get('stages', {}).get(name) or {}).get('status', 'PENDING')


def missing_required(state: dict, exclude: set[str] | None = None) -> list[str]:
    exclude = exclude or set()
    return [n for n in REQUIRED if n not in exclude and status(state, n) != 'PASS']


def validate_completion(state: dict, exclude: set[str] | None = None) -> tuple[bool, list[str]]:
    missing = missing_required(state, exclude)
    return (not missing), missing


def check_recovery(state: dict) -> tuple[bool, str]:
    """A restart/resume must leave the same mission/state and a fresh marker."""
    p = BASE / 'recovery-test.json'
    d = _load(p)
    if not d:
        return False, 'no recovery-test.json; controller restart/resume test not recorded'
    if d.get('status') != 'PASS':
        return False, f"recovery marker status={d.get('status')}"
    if not d.get('controller_pid'):
        return False, 'recovery marker has no controller_pid'
    if not d.get('state_path') or not Path(d['state_path']).is_file():
        return False, 'recovery marker state_path missing'
    if d.get('resumed_stage') in (None, '', 'PENDING'):
        return False, 'recovery marker did not record a resumed stage'
    return True, (f"recovery PASS pid={d.get('controller_pid')} "
                 f"previous={d.get('previous_pid')} stage={d.get('resumed_stage')}")


def check_boot(state: dict) -> tuple[bool, str]:
    """Verify boot enablement/linger and the dedicated boot units."""
    details = []
    ok = True
    svc = _sh(['systemctl', '--user', 'is-enabled', 'jarvis-mission.service'])
    details.append(f'jarvis-mission enabled={svc}')
    if svc != 'enabled':
        ok = False
    linger = _sh(['loginctl', 'show-user', os.environ.get('USER', 'nacho'),
                  '-p', 'Linger', '--value'])
    details.append(f'linger={linger}')
    if linger != 'yes':
        ok = False
    for unit in ('q4xl-8082-boot.service', 'agent-zero-boot.service'):
        enabled = _sh(['systemctl', '--user', 'is-enabled', unit])
        details.append(f'{unit} enabled={enabled}')
        if enabled not in ('enabled', 'static', 'generated'):
            ok = False
    return ok, '; '.join(details)


def check_compression(state: dict) -> tuple[bool, str]:
    """Require a current compression consistency + correctness report.

    The live config has 125,000 context and threshold_tokens 49,152
    (0.75 x 65,536), which is inconsistent. A report that only records the
    config is not a PASS; a correctness suite is required.
    """
    p = BASE / 'compression-test.json'
    d = _load(p)
    if not d:
        return False, 'no compression-test.json; compression consistency/correctness unverified'
    if d.get('overall') != 'PASS':
        return False, f"compression test overall={d.get('overall')}"
    if d.get('threshold_tokens') != d.get('expected_threshold_tokens'):
        return False, (f"threshold_tokens={d.get('threshold_tokens')} "
                       f"expected={d.get('expected_threshold_tokens')}")
    if not d.get('key_fact_recall_ok') or not d.get('no_lost_turns_ok') or not d.get('tool_pairing_ok'):
        return False, 'compression correctness suite missing a key check'
    return True, (f"compression PASS threshold={d.get('threshold_tokens')} "
                 f"expected={d.get('expected_threshold_tokens')}")


def check_e2e_stage(state: dict, name: str) -> tuple[bool, str]:
    """Delegation, task execution, and computer use must all be current PASS."""
    key = {
        'JARVIS_DELEGATION': 'delegation',
        'JARVIS_TASK_EXECUTION': 'task_execution',
        'JARVIS_COMPUTER_USE': 'computer_use',
    }.get(name)
    if not key:
        return False, f'unknown E2E stage {name}'
    p = BASE / 'e2e-report.json'
    d = _load(p)
    if not d:
        return False, f'no e2e-report.json; {key} not verified'
    if d.get('overall') != 'PASS':
        return False, f'e2e overall={d.get("overall")}'
    stage = (d.get('stages') or {}).get(key)
    if stage != 'PASS':
        return False, f'e2e stage {key}={stage}'
    return True, f'e2e {key}=PASS (report {p})'


def check_soak(state: dict) -> tuple[bool, str]:
    p = BASE / 'soak-report.json'
    d = _load(p)
    if not d:
        return False, 'no soak-report.json; 24-72h soak not complete'
    if d.get('completed') is not True:
        return False, f"soak completed={d.get('completed')}"
    if d.get('overall') != 'PASS':
        return False, f"soak overall={d.get('overall')}"
    return True, (f"soak PASS hours={d.get('hours')} "
                 f"start={d.get('start_utc')} end={d.get('end_utc')}")


CHECKS = {
    'RECOVERY': check_recovery,
    'BOOT_PERSISTENCE': check_boot,
    'COMPRESSION': check_compression,
    'SOAK': check_soak,
}


def run_check(state: dict, name: str) -> tuple[bool, str]:
    if name in ('JARVIS_DELEGATION', 'JARVIS_TASK_EXECUTION', 'JARVIS_COMPUTER_USE'):
        return check_e2e_stage(state, name)
    fn = CHECKS.get(name)
    if fn is None:
        return False, f'no checker for {name}'
    return fn(state)