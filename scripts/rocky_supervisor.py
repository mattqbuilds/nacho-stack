#!/usr/bin/env python
"""Nacho autostart supervisor: keeps Rocky XTTS + Hermes Gateway healthy.

Started at user logon by the HKCU Run key "NachoAutostart"
(under pythonw.exe, hidden). Responsibilities:

  1. Rocky XTTS server on 127.0.0.1:59720 — started via the existing,
     readiness-polled path `rocky_say.py --server start`; verified with
     real HTTP /health probes, never by process existence alone.
  2. Hermes Gateway — checked/started idempotently with
     `hermes gateway ensure --json` (exit 0 = ready).
  3. Strata LLM (Qwen4, port 8080) — START-ONLY: health-checked and
     started via `strata runtime start` when down with a free port.
     Never killed or restarted here (killing the resident LLM takes
     down any agent served by it); a held-but-unhealthy port (half-dead)
     is logged for manual recovery instead.

Ordering: on the first cycle after launch, Rocky is brought up (bounded
attempts) before the gateway is ensured. Strata auto-start waits a grace
period (STRATA_START_GRACE) and yields to Rocky's cold-boot GPU load
(STRATA_ROCKY_GATE). Steady state: all three health-checked every
CHECK_INTERVAL seconds, Rocky first.

Safety rails:
  * Single instance: named mutex (NachoRockySupervisor, Local scope).
  * Bounded retries: MAX_FAILURES consecutive failures -> COOLDOWN seconds
    of inaction with GIVEUP/ERROR logs (incl. server log tail), then reset.
  * logs/SUPERVISOR_PAUSE present -> maintenance mode, all actions suspended.
  * logs/rocky_server.manual_stop (written by `rocky_say.py --server stop`)
    -> Rocky is deliberately off; not restarted until the marker is removed
    or `rocky_say.py --server start` clears it.
  * Unhealthy listeners on 59720 (e.g. orphaned children from the shim/listener
    pid split) are killed with taskkill /F /T before restarting.
  * Strata (8080): start-only, never killed or restarted. The RVC
    server (59721) and rocky_cli.py are never touched, and no
    in-process XTTS fallback is ever launched.

Logs: logs/supervisor.log — tagged events:
  STARTUP (launch/start attempt), READY (health verified), CRASH (zombie
  cleanup), RESTART (recovery after failure), GIVEUP (bounded retries
  exhausted, cooldown), ERROR (failed action), PAUSE (maintenance),
  HEARTBEAT (periodic liveness + state).
Server-internal logs stay in logs/rocky_server.log and the Hermes logs.
"""
import ctypes
import json
import logging
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
LOGS_DIR = REPO_DIR / "logs"
SUPERVISOR_LOG = LOGS_DIR / "supervisor.log"
PAUSE_FILE = LOGS_DIR / "SUPERVISOR_PAUSE"
ROCKY_MANUAL_STOP = LOGS_DIR / "rocky_server.manual_stop"
ROCKY_SERVER_LOG = LOGS_DIR / "rocky_server.log"

MUTEX_NAME = "Local\\NachoRockySupervisor"

ROCKY_VENV_PYTHON = r"C:\Users\sidur\rocky-tts\venv\Scripts\python.exe"
ROCKY_CLI = str(REPO_DIR / "rocky_say.py")
ROCKY_PORT = 59720
HERMES_EXE = r"C:\Users\sidur\AppData\Local\hermes\bin\hermes.exe"

CHECK_INTERVAL = 30           # seconds between health cycles
MAX_FAILURES = 3              # consecutive failures before cooldown
COOLDOWN = 900                # seconds of inaction after MAX_FAILURES
ROCKY_START_TIMEOUT = 150     # subprocess timeout for rocky_say.py --server start
GATEWAY_ENSURE_TIMEOUT = 90   # subprocess timeout for hermes gateway ensure
GATEWAY_ENSURE_DEADLINE = 60  # --timeout passed to hermes gateway ensure
HEALTH_TIMEOUT = 3            # seconds for /health probes
HEARTBEAT_EVERY = 10          # cycles between HEARTBEAT log lines

STRATA_PORT = 8080
STRATA_CLI = r"C:\Users\sidur\AppData\Local\Strata\terminal\current\bin\strata.cmd"
STRATA_PROFILE = "ud-iq4_xs-128k"   # launch-config name (verified recovery syntax)
STRATA_START_TIMEOUT = 240          # subprocess timeout for `runtime start`
STRATA_READY_WAIT = 210             # poll health this long after a start call
STRATA_START_GRACE = 120            # no strata attempt this long after supervisor start
STRATA_ROCKY_GATE = 300             # if rocky is still down, try strata after this anyway

log = logging.getLogger("rocky_supervisor")
_mutex_handle = None  # keep the mutex handle alive for the process lifetime


def setup_logging():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S")
    file_handler = logging.FileHandler(SUPERVISOR_LOG, encoding="utf-8")
    file_handler.setFormatter(fmt)
    log.addHandler(file_handler)
    if sys.stdout is not None:  # absent under pythonw
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(fmt)
        log.addHandler(stream_handler)
    log.setLevel(logging.INFO)


def acquire_single_instance():
    """Named-mutex guard; returns False if another supervisor is running."""
    global _mutex_handle
    kernel32 = ctypes.windll.kernel32
    _mutex_handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not _mutex_handle:
        return False
    if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return False
    return True


def rocky_healthy():
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{ROCKY_PORT}/health", timeout=HEALTH_TIMEOUT
        ) as resp:
            return resp.status == 200
    except Exception:
        return False


def gateway_ensure():
    """(ready, detail, instance_id) via `hermes gateway ensure` — idempotent check+start.

    instance_id changes whenever a new gateway process takes over, which lets
    check_gateway notice crash-restarts that happen between monitoring cycles.
    """
    try:
        proc = subprocess.run(
            [HERMES_EXE, "gateway", "ensure", "--json", "--timeout",
             str(GATEWAY_ENSURE_DEADLINE)],
            capture_output=True, text=True, timeout=GATEWAY_ENSURE_TIMEOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return False, "ensure subprocess timed out", None
    except Exception as exc:
        return False, f"ensure could not run: {exc}", None
    try:
        data = json.loads(proc.stdout)
        state = data.get("state", "?")
        endpoint = data.get("endpoint") or {}
        instance_id = endpoint.get("instance_id")
        origin = endpoint.get("api_origin") or ""
        port = origin.rsplit(":", 1)[-1] if ":" in origin else "?"
    except Exception:
        state, instance_id, port = "?", None, "?"
    return (proc.returncode == 0,
            f"exit={proc.returncode} state={state} port={port}",
            instance_id)


def port_owner_pids(port):
    """PIDs of processes LISTENING on `port` (Windows netstat)."""
    pids = set()
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True, text=True, timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ).stdout
    except Exception:
        return pids
    for line in out.splitlines():
        parts = line.split()
        # TCP  <local-addr>  <foreign-addr>  LISTENING  <pid>
        if (len(parts) >= 5 and parts[0].upper() == "TCP"
                and parts[3].upper() == "LISTENING"
                and parts[1].rsplit(":", 1)[-1] == str(port)):
            try:
                pids.add(int(parts[4]))
            except ValueError:
                pass
    pids.discard(0)
    return pids


def kill_tree(pid):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                   capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)


def log_tail(path, n=15):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readlines()[-n:]).strip() or "(empty)"
    except Exception:
        return "(log unavailable)"


def start_rocky():
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)  # rocky_say.py hardens itself anyway
    try:
        proc = subprocess.run(
            [ROCKY_VENV_PYTHON, ROCKY_CLI, "--server", "start"],
            cwd=str(REPO_DIR), env=env, capture_output=True, text=True,
            timeout=ROCKY_START_TIMEOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return proc.returncode == 0, ((proc.stdout or "") + (proc.stderr or "")).strip()
    except subprocess.TimeoutExpired:
        return False, "start subprocess timed out"
    except Exception as exc:
        return False, f"start could not run: {exc}"


def check_rocky(state):
    if rocky_healthy():
        pids = tuple(sorted(port_owner_pids(ROCKY_PORT)))
        prev = state.get("last_pids")
        if state["last_ready"] is not True:
            if state["failures"] or state["cooldown_until"]:
                log.info("[RESTART] rocky XTTS recovered, healthy (listener pid(s): %s)", list(pids))
            else:
                log.info("[READY] rocky XTTS healthy at launch (listener pid(s): %s)", list(pids))
        elif prev and pids and set(prev) != set(pids):
            # Listener changed between cycles: rocky crashed and something
            # replaced it faster than the 30s monitoring cycle could observe.
            log.info("[RESTART] rocky XTTS listener replaced while monitored "
                     "(pids %s -> %s)", list(prev), list(pids))
        state.update(failures=0, cooldown_until=0.0, last_ready=True, last_pids=pids)
        return
    state["last_ready"] = False
    now = time.time()
    if now < state["cooldown_until"]:
        return  # waiting out the cooldown; stay quiet
    owners = port_owner_pids(ROCKY_PORT)
    if owners:
        log.warning("[CRASH] rocky port %d held by unhealthy pid(s) %s; killing trees",
                    ROCKY_PORT, owners)
        for pid in sorted(owners):
            kill_tree(pid)
        time.sleep(3)
    started = time.time()
    log.info("[STARTUP] starting rocky XTTS server")
    ok, output = start_rocky()
    if rocky_healthy():
        pids = sorted(port_owner_pids(ROCKY_PORT))
        log.info("[READY] rocky XTTS healthy in %.1fs (listener pid(s): %s, start exit=%s)",
                 time.time() - started, pids, ok)
        state.update(failures=0, cooldown_until=0.0, last_ready=True)
    else:
        state["failures"] += 1
        log.error("[ERROR] rocky start attempt failed (%d/%d): %s",
                  state["failures"], MAX_FAILURES, output[-400:] or "(no output)")
        if state["failures"] >= MAX_FAILURES:
            state["failures"] = 0
            state["cooldown_until"] = now + COOLDOWN
            log.error("[GIVEUP] rocky after %d consecutive failures; cooling down %ds. "
                      "%s tail:\n%s", MAX_FAILURES, COOLDOWN,
                      ROCKY_SERVER_LOG.name, log_tail(ROCKY_SERVER_LOG))


def check_gateway(state):
    ready, detail, instance_id = gateway_ensure()
    if ready:
        prev = state.get("last_instance")
        if state["last_ready"] is not True:
            if state["failures"] or state["cooldown_until"]:
                log.info("[RESTART] hermes gateway recovered, ready (%s)", detail)
            else:
                log.info("[READY] hermes gateway ready at launch (%s)", detail)
        elif prev and instance_id and instance_id != prev:
            # Replaced between cycles (crash + restart by ensure or by the
            # desktop app) while we still believed it was the same process.
            log.info("[RESTART] hermes gateway was replaced while monitored "
                     "(instance %s -> %s, %s)", prev[:8], instance_id[:8], detail)
        state.update(failures=0, cooldown_until=0.0, last_ready=True,
                     last_instance=instance_id or state.get("last_instance"))
        return
    state["last_ready"] = False
    now = time.time()
    if now < state["cooldown_until"]:
        return
    state["failures"] += 1
    log.error("[ERROR] hermes gateway not ready (%d/%d): %s",
              state["failures"], MAX_FAILURES, detail)
    if state["failures"] >= MAX_FAILURES:
        state["failures"] = 0
        state["cooldown_until"] = now + COOLDOWN
        log.error("[GIVEUP] hermes gateway after %d consecutive failures; "
                  "cooling down %ds", MAX_FAILURES, COOLDOWN)


def strata_healthy():
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{STRATA_PORT}/health", timeout=HEALTH_TIMEOUT + 2
        ) as resp:
            return resp.status == 200
    except Exception:
        return False


def strata_start():
    """Start-only: `strata runtime start --profile <launch-config>`."""
    try:
        proc = subprocess.run(
            [STRATA_CLI, "runtime", "start", "--profile", STRATA_PROFILE],
            capture_output=True, text=True, timeout=STRATA_START_TIMEOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return proc.returncode == 0, ((proc.stdout or "") + (proc.stderr or "")).strip()
    except subprocess.TimeoutExpired:
        return False, "runtime start subprocess timed out"
    except Exception as exc:
        return False, f"runtime start could not run: {exc}"


def check_strata(state, supervisor_start, rocky_ready):
    """START-ONLY supervision of the resident Strata LLM.

    Health-gated start when down: after a boot grace period, yielding to
    Rocky's GPU load, and never when port 8080 is held (half-dead
    suspicion -> manual recovery). This supervisor never kills Strata:
    killing the resident LLM takes down any agent served by it.
    """
    if strata_healthy():
        if state["last_ready"] is not True:
            if state["failures"] or state["cooldown_until"]:
                log.info("[RESTART] strata recovered, healthy (port %d)", STRATA_PORT)
            else:
                log.info("[READY] strata healthy at launch (port %d)", STRATA_PORT)
        state.update(failures=0, cooldown_until=0.0, last_ready=True)
        return
    state["last_ready"] = False
    now = time.time()
    if now < state["cooldown_until"]:
        return  # waiting out the cooldown; stay quiet
    elapsed = now - supervisor_start
    if elapsed < STRATA_START_GRACE:
        return  # boot grace: the user may be starting strata manually
    if not rocky_ready and elapsed < STRATA_ROCKY_GATE:
        return  # GPU-contention gate: let rocky finish loading first
    state["failures"] += 1
    owners = port_owner_pids(STRATA_PORT)
    if owners:
        log.error("[ERROR] strata unhealthy but port %d held by pid(s) %s (%d/%d); "
                  "not auto-killing (half-dead suspicion). Manual recovery: "
                  "strata runtime stop --profile %s, then start",
                  STRATA_PORT, sorted(owners), state["failures"], MAX_FAILURES,
                  STRATA_PROFILE)
    else:
        log.info("[STARTUP] starting strata (profile %s)", STRATA_PROFILE)
        ok, output = strata_start()
        deadline = time.time() + STRATA_READY_WAIT
        while time.time() < deadline and not strata_healthy():
            time.sleep(10)
        if strata_healthy():
            log.info("[READY] strata healthy after start attempt (exit=%s)", ok)
            state.update(failures=0, cooldown_until=0.0, last_ready=True)
            return
        log.error("[ERROR] strata still unhealthy after start attempt (%d/%d): %s",
                  state["failures"], MAX_FAILURES, output[-400:] or "(no output)")
    if state["failures"] >= MAX_FAILURES:
        state["failures"] = 0
        state["cooldown_until"] = now + COOLDOWN
        log.error("[GIVEUP] strata after %d consecutive failures; cooling down %ds "
                  "(manual recovery: strata runtime stop --profile %s, then start)",
                  MAX_FAILURES, COOLDOWN, STRATA_PROFILE)


def main():
    setup_logging()
    if not acquire_single_instance():
        log.info("[STARTUP] another supervisor holds the mutex; exiting")
        return
    log.info("[STARTUP] supervisor online (pid=%d, cycle=%ds, max_failures=%d, cooldown=%ds)",
             os.getpid(), CHECK_INTERVAL, MAX_FAILURES, COOLDOWN)
    supervisor_start = time.time()
    rocky_state = {"failures": 0, "cooldown_until": 0.0, "last_ready": None,
                   "last_pids": None}
    gateway_state = {"failures": 0, "cooldown_until": 0.0, "last_ready": None,
                     "last_instance": None}
    strata_state = {"failures": 0, "cooldown_until": 0.0, "last_ready": None}
    paused_logged = False
    manual_stop_logged = False
    first_cycle = True
    cycles = 0
    while True:
        try:
            if PAUSE_FILE.exists():
                if not paused_logged:
                    log.info("[PAUSE] %s present; maintenance mode, all actions suspended",
                             PAUSE_FILE.name)
                    paused_logged = True
                time.sleep(CHECK_INTERVAL)
                continue
            if paused_logged:
                log.info("[STARTUP] maintenance mode ended; resuming")
                paused_logged = False

            if ROCKY_MANUAL_STOP.exists():
                if not manual_stop_logged:
                    log.info("[PAUSE] rocky manual-stop marker present; rocky will not be "
                             "started until the marker is removed or `rocky_say.py "
                             "--server start` clears it")
                    manual_stop_logged = True
            else:
                manual_stop_logged = False
                if first_cycle:
                    # Login ordering: bring rocky up (bounded) before the gateway.
                    # check_rocky also logs adoption when rocky is already healthy.
                    attempts = 0
                    while attempts < MAX_FAILURES:
                        check_rocky(rocky_state)
                        if rocky_healthy():
                            break
                        attempts += 1
                else:
                    check_rocky(rocky_state)

            check_gateway(gateway_state)
            check_strata(strata_state, supervisor_start,
                         rocky_state["last_ready"] is True)
            first_cycle = False

            cycles += 1
            if cycles % HEARTBEAT_EVERY == 0:
                log.info("[HEARTBEAT] rocky=%s gateway=%s strata=%s rocky_listener_pids=%s",
                         "up" if rocky_healthy() else "DOWN",
                         "up" if gateway_state["last_ready"] else "DOWN",
                         "up" if strata_state["last_ready"] else "DOWN",
                         sorted(port_owner_pids(ROCKY_PORT)) or "-")
        except Exception:
            log.exception("[ERROR] supervisor cycle failed")
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()