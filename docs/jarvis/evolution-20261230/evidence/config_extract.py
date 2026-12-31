#!/usr/bin/env python3
"""Extract the comparable config (Cmd/Entrypoint/mounts/RW/restart policy) from the
saved production snapshot or from the live q4xl-8082 container, as JSON on stdout."""
import json
import subprocess
import sys


def extract(cfg):
    return [
        cfg["Config"]["Cmd"],
        cfg["Config"]["Entrypoint"],
        [(m["Source"], m["Destination"], m.get("RW")) for m in cfg["Mounts"]],
        cfg["HostConfig"]["RestartPolicy"]["Name"],
    ]


mode = sys.argv[1]
if mode == "snapshot":
    raw = open("evidence/production-snapshot-20261230.json").read()
    obj, _ = json.JSONDecoder().raw_decode(raw)
    if isinstance(obj, list):
        cfg = obj[0]
    elif isinstance(obj, dict) and "Config" in obj:
        cfg = obj
    else:
        cfg = next(v for v in obj.values() if isinstance(v, dict) and "Config" in v)
else:
    live = json.loads(subprocess.check_output(["podman", "inspect", "q4xl-8082"]))
    cfg = live[0]

print(json.dumps(extract(cfg)))