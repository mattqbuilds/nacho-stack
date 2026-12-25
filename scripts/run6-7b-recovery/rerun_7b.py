#!/usr/bin/env python3
"""Re-run only 7b-post-restore-check against current production.

The Run6 acceptance JSON is never overwritten: the original 7b exit-124 entry is
preserved here and the re-run result is appended to a new rerun JSON + JSONL audit
trail. No production inference config is written by this runner.
"""
import json
import os
import pathlib
import sys
import time

BACKUP = pathlib.Path("/var/home/nacho/.hermes/backups/2026-12-24-hermes-context-fix")
sys.path.insert(0, str(BACKUP))
import acceptance_final as af  # noqa: E402

BEFORE_JSON = BACKUP / "acceptance-final.json"
AFTER_JSON = BACKUP / "acceptance-rerun-7b.json"
AUDIT_JSONL = BACKUP / "acceptance-final-audit.jsonl"


def _load_before():
    records = json.loads(BEFORE_JSON.read_text())
    return next((r for r in records if "7b" in r.get("test", "")), None)


def _production_config():
    aux = af.run([af.HERMES, "config", "get", "auxiliary.compression.base_url"], timeout=30)
    thr = af.run([af.HERMES, "config", "get", "compression.threshold"], timeout=30)
    aux_out = aux.get("stdout", "").strip()
    thr_out = thr.get("stdout", "").strip()
    return {
        "aux_base_url": aux_out,
        "threshold": thr_out,
        "matches_production": aux_out == "http://127.0.0.1:8080/v1" and thr_out == "0.75",
        "aux_exit": aux.get("exit"),
        "threshold_exit": thr.get("exit"),
    }


def _stray_clients():
    ps = af.run(["ps", "-eo", "pid,ppid,pgid,stat,cmd"], timeout=10)
    me = str(os.getpid())
    out = []
    for ln in ps.get("stdout", "").splitlines():
        low = ln.lower()
        if "hermes chat" in low and "--oneshot" in low and "post-restore check" in low:
            if me in ln or "rerun_7b" in low or "ps -eo" in low:
                continue
            out.append(ln)
    return out


def _lease_files():
    out = []
    gl = pathlib.Path.home() / ".local/state/hermes/gateway-locks"
    for p in gl.glob("*"):
        if p.is_file():
            try:
                st = p.stat()
            except OSError:
                continue
            out.append({"path": str(p), "size": st.st_size, "mtime": st.st_mtime,
                        "kind": "gateway_lock"})
    for p in pathlib.Path("/var/home/nacho/.hermes/installs").glob("*/leases/*/*"):
        if p.is_file():
            try:
                st = p.stat()
            except OSError:
                continue
            out.append({"path": str(p), "size": st.st_size, "mtime": st.st_mtime,
                        "kind": "client_lease"})
    return out


def _lease_check(clean=False):
    """Report/clean zero-byte client leases; leave the live gateway lease/lock alone."""
    files = _lease_files()
    client = [f for f in files if f["kind"] == "client_lease" and f["size"] == 0]
    gateway_json = pathlib.Path.home() / ".local/state/hermes/gateway-locks/host-gateway.json"
    gateway_lock = pathlib.Path.home() / ".local/state/hermes/gateway-locks/host-gateway.lock"
    pid = None
    updated = None
    if gateway_json.exists():
        try:
            d = json.loads(gateway_json.read_text())
            pid = d.get("pid")
            updated = d.get("updatedAt")
        except Exception:
            pass
    alive = False
    if pid is not None:
        r = af.run(["ps", "-p", str(pid), "-o", "pid="], timeout=10)
        alive = bool((r.get("stdout") or "").strip()) and r.get("exit") == 0
    removed = []
    if clean:
        for f in client:
            try:
                pathlib.Path(f["path"]).unlink()
                removed.append(f["path"])
            except OSError:
                pass
    after = _lease_files()
    client_after = [f for f in after if f["kind"] == "client_lease" and f["size"] == 0]
    return {
        "gateway_lease": {"path": str(gateway_json), "pid": pid, "alive": alive,
                          "updated_at": updated},
        "gateway_lock": {"path": str(gateway_lock),
                        "size": gateway_lock.stat().st_size if gateway_lock.exists() else None},
        "client_leases_before": [f["path"] for f in client],
        "removed_client_leases": removed,
        "client_leases_after": [f["path"] for f in client_after],
        "clean": bool(alive and not client_after),
        "note": ("zero-byte client leases removed; the gateway JSON/lock is the live "
                 "gateway lease/lock, not a stale client lease."),
    }


def main():
    before = _load_before()
    if before is None:
        print("NO_BEFORE_7B_ENTRY", flush=True)
        return 2
    config = _production_config()
    lease_before = _lease_check(clean=True)
    idle, waited, ping = af._wait_model_idle(timeout=240, poll=5)
    diag = af._diag_snapshot()
    diag["model_idle_before_7b"] = idle
    diag["model_idle_waited_seconds"] = waited
    diag["idle_ping_exit"] = ping.get("exit") if ping else None
    diag["idle_ping_seconds"] = ping.get("seconds") if ping else None
    post = af.post_restore_check(diag=diag, idle=idle, idle_waited=waited, idle_ping=ping)
    cli = post["cli"]
    lease_after = _lease_check(clean=True)
    lease_clean = bool(lease_after.get("clean") and not lease_after.get("client_leases_after"))
    stray = _stray_clients()
    after = {
        "test": "7b-post-restore-check",
        "exit": cli["exit"],
        "session_id": cli.get("session_id"),
        "seconds": cli["seconds"],
        "response_tail": ((cli.get("gateway_line") or "").strip().splitlines()[-1][:300]
                          if cli.get("gateway_line", "").strip() else
                          (cli.get("stdout") or "").strip().splitlines()[-1][:300]
                          if cli.get("stdout", "").strip() else ""),
        "stderr_tail": cli.get("stderr", "").strip().splitlines()[-1][:500]
        if cli.get("stderr", "").strip() else "",
        "acceptance": bool(post["acceptance"] and config.get("matches_production")
                          and not stray and lease_clean),
        "status": post.get("status"),
        "linger_killed": cli.get("linger_killed", False),
        "gateway_ok": cli.get("gateway_ok", False),
        "http": post["http"],
        "cli": cli,
        "warnings": post["warnings"],
        "production_config": config,
        "stray_client_processes": stray,
        "lease_check": {"before": lease_before, "after": lease_after,
                        "clean": lease_clean},
        "model_idle_before_7b": idle,
        "model_idle_waited_seconds": waited,
        "diagnostics": diag,
    }
    payload = {"run6_before": before, "run7_after": after}
    AFTER_JSON.write_text(json.dumps(payload, indent=2))
    with AUDIT_JSONL.open("a") as f:
        f.write(json.dumps({"event": "run7-7b-after",
                            "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                            "run6_before": before, "run7_after": after},
                           ensure_ascii=False) + "\n")
    print(json.dumps({
        "report": str(AFTER_JSON),
        "audit": str(AUDIT_JSONL),
        "before_exit": before.get("exit"),
        "after_exit": after["exit"],
        "after_acceptance": after["acceptance"],
        "linger_killed": after["linger_killed"],
        "gateway_ok": after["gateway_ok"],
        "http_ok": after["http"].get("ok"),
        "lease_clean": after["lease_check"]["clean"],
        "gateway_alive": after["lease_check"]["after"]["gateway_lease"].get("alive"),
        "removed_client_leases": after["lease_check"]["after"].get("removed_client_leases"),
        "production_config": config,
        "stray_clients": stray,
    }, indent=2))
    return 0 if after["acceptance"] else 1


if __name__ == "__main__":
    sys.exit(main())
