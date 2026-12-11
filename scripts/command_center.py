#!/usr/bin/env python3
"""Nacho Command Center — read-only dashboard for the local AI stack.

Zero dependencies (stdlib only). Serves a dark-themed HTML dashboard plus
a JSON status API on http://127.0.0.1:8100.

What it watches:
  * LLM/TTS services  — HTTP probes against local endpoints (see SERVICES)
  * GPUs              — nvidia-smi (memory, util, temp, power)
  * RAM               — Windows GlobalMemoryStatusEx
  * Automation state  — health_watch_state.json, bug_scan_state.json

It never starts/stops anything. Probes only.

Usage:
    python command_center.py             # serve dashboard on :8100
    python command_center.py --port 9000
    python command_center.py --open      # also open the default browser
    python command_center.py --once      # print one status snapshot, exit

To keep it running at login: drop a shortcut to command_center.bat into
shell:startup (Win+R -> shell:startup).
"""

from __future__ import annotations

import argparse
import ctypes
import json
import subprocess
import sys
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen, Request

# --------------------------------------------------------------------------
# Configuration — edit this list to add/remove watched services.
#   url:          base URL (None = "not configured" placeholder card)
#   health:       path to probe; any HTTP response (even 404) counts as up
#   hint:         shown on the card when the service is offline
# --------------------------------------------------------------------------
SERVICES = [
    {
        "key": "qwen4",
        "name": "Qwen4-35B-A3B",
        "role": "primary LLM · Strata",
        "url": "http://127.0.0.1:8080",
        "health": "/health",
        "hint": "Strata app → profile ud-iq4_xs-128k",
    },
    {
        "key": "qwen9b",
        "name": "Qwen3.5-9B",
        "role": "secondary LLM · Strata",
        "url": "http://127.0.0.1:18436",
        "health": "/health",
        "hint": "Strata app → Qwen3.5-9B profile",
    },
    {
        "key": "xtts",
        "name": "XTTS v2 (Merida)",
        "role": "TTS endpoint",
        "url": "http://127.0.0.1:18434",
        "health": "/health",
        "hint": "see xtts_config_documentation.md",
    },
    {
        "key": "rocky_xtts",
        "name": "Rocky TTS server",
        "role": "voice synth · GPU1",
        "url": "http://127.0.0.1:59720",
        "health": "/",
        "hint": "python rocky_say.py --server start",
    },
    {
        "key": "rocky_rvc",
        "name": "Rocky RVC server",
        "role": "voice conversion · GPU1",
        "url": "http://127.0.0.1:59721",
        "health": "/",
        "hint": "python rocky_say.py --rvc-server start",
    },
    {
        "key": "frigate",
        "name": "Frigate NVR",
        "role": "camera AI · Ubuntu PC",
        "url": None,  # set to e.g. "http://192.168.x.x:5000" when desired
        "health": "/",
        "hint": "set url in SERVICES to watch this box",
    },
]

STATE_FILES = {
    "health_watch": Path(r"C:\nacho-eval\health_watch_state.json"),
    "bug_scan": Path(r"C:\nacho-eval\bug_scan_state.json"),
}

PROBE_TIMEOUT = 2.5  # seconds per service
REFRESH_MS = 5000    # dashboard auto-refresh interval


# --------------------------------------------------------------------------
# Probes
# --------------------------------------------------------------------------
def probe_service(svc: dict) -> dict:
    out = {k: svc[k] for k in ("key", "name", "role", "url", "hint")}
    out["up"] = False
    out["latency_ms"] = None
    out["status_code"] = None
    out["detail"] = {}
    out["error"] = None

    if not svc.get("url"):
        out["error"] = "not configured"
        return out

    url = svc["url"] + (svc.get("health") or "/")
    t0 = time.perf_counter()
    try:
        req = Request(url, headers={"User-Agent": "nacho-command-center"})
        with urlopen(req, timeout=PROBE_TIMEOUT) as resp:
            out["up"] = True
            out["latency_ms"] = round((time.perf_counter() - t0) * 1000)
            out["status_code"] = resp.status
            body = resp.read(65536)
            try:
                data = json.loads(body)
            except Exception:
                data = None
            if isinstance(data, dict):
                det = {}
                if "model" in data:
                    det["model"] = str(data["model"])
                if "max_context" in data:
                    det["context"] = f"{data['max_context']:,}"
                if "loaded" in data:
                    det["loaded"] = "yes" if data["loaded"] else "no"
                if "images" in data:
                    det["vision"] = "yes" if data["images"] else "no"
                if "status" in data and "model" not in data:
                    det["status"] = str(data["status"])
                out["detail"] = det
            elif out["status_code"] != 200:
                out["detail"] = {"note": f"HTTP {out['status_code']} (server responding)"}
    except Exception as exc:  # connection refused, timeout, etc.
        out["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        out["error"] = type(exc).__name__
    return out


def probe_gpus() -> list[dict]:
    try:
        cmd = [
            "nvidia-smi",
            "--query-gpu=index,name,memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw",
            "--format=csv,noheader,nounits",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
        gpus = []
        for line in res.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 7:
                continue
            gpus.append({
                "index": parts[0],
                "name": parts[1],
                "mem_used_mib": float(parts[2]),
                "mem_total_mib": float(parts[3]),
                "util_pct": float(parts[4]),
                "temp_c": float(parts[5]),
                "power_w": None if parts[6].startswith("[") else float(parts[6]),
            })
        return gpus
    except Exception:
        return []


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def probe_ram() -> dict:
    try:
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        total_gb = stat.ullTotalPhys / 2**30
        return {
            "total_gb": round(total_gb, 1),
            "used_gb": round(total_gb * stat.dwMemoryLoad / 100, 1),
            "pct": stat.dwMemoryLoad,
        }
    except Exception:
        return {}


def _ago(epoch: float) -> str:
    delta = time.time() - epoch
    if delta < 90:
        return "just now"
    for unit, secs in (("d", 86400), ("h", 3600), ("m", 60)):
        if delta >= secs:
            return f"{int(delta // secs)} {unit} ago"
    return f"{int(delta)} s ago"


def probe_state_files() -> dict:
    out = {}
    for key, path in STATE_FILES.items():
        entry = {"path": str(path), "present": path.exists()}
        if entry["present"]:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                entry["mtime"] = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                entry["data"] = data
            except Exception as exc:
                entry["error"] = str(exc)
        out[key] = entry
    return out


def build_snapshot() -> dict:
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=10) as ex:
        svc_futs = [ex.submit(probe_service, s) for s in SERVICES]
        gpu_fut = ex.submit(probe_gpus)
        ram_fut = ex.submit(probe_ram)
        state_fut = ex.submit(probe_state_files)
        services = [f.result() for f in svc_futs]
        gpus = gpu_fut.result()
        ram = ram_fut.result()
        state = state_fut.result()

    # Shape automation cards from raw state-file data
    hw = state.get("health_watch", {})
    hw_card = {"present": hw.get("present", False)}
    if hw.get("data"):
        d = hw["data"]
        hw_card["commit_pct"] = d.get("commit_pct")
        hw_card["overflow"] = d.get("overflow")
        hw_card["cannot_compress"] = d.get("cannot_compress")
        la = (d.get("last_alert") or {}).get("compression")
        if la:
            hw_card["last_compress_alert"] = _ago(la)
        hw_card["mtime"] = hw.get("mtime")

    bs = state.get("bug_scan", {})
    bs_card = {"present": bs.get("present", False)}
    if bs.get("data"):
        d = bs["data"]
        bs_card["threads_reported"] = len(d.get("reported", []))
        lr = d.get("last_run")
        if lr:
            try:
                bs_card["last_run"] = datetime.fromisoformat(lr).astimezone().strftime("%Y-%m-%d %H:%M")
            except Exception:
                bs_card["last_run"] = str(lr)
        bs_card["mtime"] = bs.get("mtime")

    return {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "probe_ms": round((time.time() - t0) * 1000),
        "services": services,
        "gpus": gpus,
        "ram": ram,
        "automation": {"health_watch": hw_card, "bug_scan": bs_card},
        "refresh_ms": REFRESH_MS,
    }


# --------------------------------------------------------------------------
# Dashboard HTML (static shell; JS renders from /api/status)
# --------------------------------------------------------------------------
HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nacho Command Center</title>
<style>
  :root{
    --bg:#0d1117; --card:#161b22; --border:#30363d; --text:#e6edf3;
    --muted:#8b949e; --ok:#3fb950; --warn:#d29922; --crit:#f85149;
    --accent:#ffa657; --mono:'Cascadia Mono',Consolas,'Courier New',monospace;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
       font-size:14px;line-height:1.45}
  header{display:flex;flex-wrap:wrap;align-items:baseline;gap:12px;
         padding:18px 22px 10px;border-bottom:1px solid var(--border)}
  h1{font-size:19px;margin:0;letter-spacing:.4px}
  h1 .dot{color:var(--accent)}
  .sub{color:var(--muted);font-size:12.5px}
  #clock{margin-left:auto;font-family:var(--mono);font-size:15px;color:var(--accent)}
  #banner{display:none;margin:10px 22px 0;padding:8px 12px;border-radius:6px;
          background:rgba(248,81,73,.12);border:1px solid var(--crit);color:var(--crit)}
  main{padding:14px 22px 30px;max-width:1200px}
  h2{font-size:12px;text-transform:uppercase;letter-spacing:1.2px;
     color:var(--muted);margin:22px 0 10px}
  .grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(270px,1fr))}
  .card{background:var(--card);border:1px solid var(--border);border-radius:8px;
        padding:13px 15px;min-width:0}
  .card .top{display:flex;align-items:center;gap:8px;margin-bottom:2px}
  .card .name{font-weight:600;font-size:14.5px}
  .card .role{color:var(--muted);font-size:12px;margin-bottom:8px}
  .pill{margin-left:auto;font-size:10.5px;font-weight:700;letter-spacing:.8px;
        padding:2px 8px;border-radius:20px}
  .pill.ok{background:rgba(63,185,80,.15);color:var(--ok);border:1px solid rgba(63,185,80,.4)}
  .pill.off{background:rgba(248,81,73,.12);color:var(--crit);border:1px solid rgba(248,81,73,.4)}
  .pill.na{background:rgba(139,148,158,.12);color:var(--muted);border:1px solid var(--border)}
  .kv{display:flex;justify-content:space-between;gap:10px;padding:2.5px 0;
      border-bottom:1px dotted rgba(48,54,61,.6);font-size:12.8px}
  .kv:last-child{border-bottom:none}
  .kv .k{color:var(--muted)}
  .kv .v{font-family:var(--mono);text-align:right;word-break:break-all}
  .hint{margin-top:8px;font-family:var(--mono);font-size:11.5px;color:var(--muted);
        background:rgba(139,148,158,.07);border-radius:4px;padding:4px 7px}
  .lat{font-family:var(--mono);font-size:12px;color:var(--muted);margin-top:6px}
  .bar{height:7px;background:rgba(139,148,158,.15);border-radius:4px;overflow:hidden;margin:6px 0 2px}
  .bar>i{display:block;height:100%;border-radius:4px;background:var(--ok);transition:width .4s}
  .bar>i.warn{background:var(--warn)} .bar>i.crit{background:var(--crit)}
  .bignum{font-family:var(--mono);font-size:20px}
  .small{color:var(--muted);font-size:12px}
  footer{padding:10px 22px 24px;color:var(--muted);font-size:11.5px;
         border-top:1px solid var(--border)}
  code{font-family:var(--mono);font-size:11px}
</style>
</head>
<body>
<header>
  <h1><span class="dot">&#9679;</span> NACHO COMMAND CENTER</h1>
  <span class="sub">read-only &middot; local stack monitor</span>
  <span id="clock">--:--:--</span>
</header>
<div id="banner">Status server unreachable — retrying&hellip;</div>
<main>
  <h2>Services</h2>
  <div class="grid" id="services"></div>
  <h2>Hardware</h2>
  <div class="grid" id="hardware"></div>
  <h2>Automation</h2>
  <div class="grid" id="automation"></div>
</main>
<footer>
  binds 127.0.0.1 only &middot; probes, never controls &middot;
  <code>nacho-stack/scripts/command_center.py</code> &middot; refresh <span id="rf">5</span>s
</footer>
<script>
const $ = id => document.getElementById(id);
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function bar(pct){
  const cls = pct>=90?'crit':pct>=70?'warn':'';
  return `<div class="bar"><i class="${cls}" style="width:${Math.min(pct,100)}%"></i></div>`;
}
function kvs(detail){
  return Object.entries(detail||{}).map(([k,v])=>
    `<div class="kv"><span class="k">${esc(k)}</span><span class="v">${esc(v)}</span></div>`).join('');
}
function serviceCard(s){
  let pill, body;
  if(!s.url){ pill='<span class="pill na">NOT CONFIG</span>';
    body=`<div class="small">${esc(s.error||'')}</div>`;
  } else if(s.up){ pill=`<span class="pill ok">ONLINE</span>`;
    body=kvs(s.detail);
  } else { pill='<span class="pill off">OFFLINE</span>';
    body=`<div class="small">${esc(s.error||'no response')}</div>`;
  }
  const lat = s.latency_ms!=null?`<div class="lat">${s.latency_ms} ms &middot; ${esc(s.url||'')}</div>`:'';
  const hint = (!s.up && s.hint)?`<div class="hint">${esc(s.hint)}</div>`:'';
  return `<div class="card"><div class="top"><span class="name">${esc(s.name)}</span>${pill}</div>
    <div class="role">${esc(s.role)}</div>${body}${lat}${hint}</div>`;
}
function gpuCard(g){
  const memPct = g.mem_total_mib? g.mem_used_mib/g.mem_total_mib*100 : 0;
  const power = g.power_w!=null?`<div class="kv"><span class="k">power</span><span class="v">${g.power_w} W</span></div>`:'';
  return `<div class="card"><div class="top"><span class="name">GPU ${esc(g.index)} &middot; ${esc(g.name)}</span></div>
    <div class="role">utilization</div>
    <span class="bignum">${g.util_pct}%</span>${bar(g.util_pct)}
    <div class="kv"><span class="k">vram</span><span class="v">${(g.mem_used_mib/1024).toFixed(1)} / ${(g.mem_total_mib/1024).toFixed(1)} GB</span></div>
    ${bar(memPct)}
    <div class="kv"><span class="k">temp</span><span class="v">${g.temp_c}&deg;C</span></div>${power}</div>`;
}
function ramCard(r){
  if(!r||r.pct==null) return '';
  return `<div class="card"><div class="top"><span class="name">System RAM</span></div>
    <div class="role">memory load</div>
    <span class="bignum">${r.pct}%</span>${bar(r.pct)}
    <div class="kv"><span class="k">used</span><span class="v">${r.used_gb} / ${r.total_gb} GB</span></div></div>`;
}
function automationCards(a){
  const hw=a.health_watch||{}, bs=a.bug_scan||{};
  let h='';
  if(hw.present){
    const cp=hw.commit_pct;
    h+=`<div class="card"><div class="top"><span class="name">Strata Health Watch</span>
      <span class="pill ok">ACTIVE</span></div>
      <div class="role">commit / compression state</div>
      ${cp!=null?`<span class="bignum">${cp}%</span>${bar(cp)}
      <div class="small">GPU commit</div>`:''}
      ${kvs({overflow:hw.overflow,'cannot compress':hw.cannot_compress,
             'last compress alert':hw.last_compress_alert,'state mtime':hw.mtime})}</div>`;
  } else {
    h+=`<div class="card"><div class="top"><span class="name">Strata Health Watch</span>
      <span class="pill na">NO STATE</span></div><div class="small">state file missing</div></div>`;
  }
  if(bs.present){
    h+=`<div class="card"><div class="top"><span class="name">Bug-Scan Apprentice</span>
      <span class="pill ok">TRACKED</span></div>
      <div class="role">findings dispatcher</div>
      ${kvs({'threads reported':bs.threads_reported,'last run':bs.last_run,'state mtime':bs.mtime})}</div>`;
  } else {
    h+=`<div class="card"><div class="top"><span class="name">Bug-Scan Apprentice</span>
      <span class="pill na">NO STATE</span></div><div class="small">state file missing</div></div>`;
  }
  return h;
}
function render(d){
  $('services').innerHTML = (d.services||[]).map(serviceCard).join('');
  $('hardware').innerHTML = (d.gpus||[]).map(gpuCard).join('') + ramCard(d.ram);
  $('automation').innerHTML = automationCards(d.automation||{});
  $('rf').textContent = Math.round((d.refresh_ms||5000)/1000);
}
async function tick(){
  try{
    const r = await fetch('/api/status',{cache:'no-store'});
    render(await r.json());
    $('banner').style.display='none';
  }catch(e){ $('banner').style.display='block'; }
}
setInterval(()=>{ $('clock').textContent=new Date().toLocaleTimeString(); },1000);
setInterval(tick, 5000); tick();
</script>
</body>
</html>
"""


# --------------------------------------------------------------------------
# HTTP server
# --------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "NachoCC/1.0"

    def log_message(self, format, *args):  # keep console quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/status":
            try:
                snap = build_snapshot()
                self._send(200, json.dumps(snap).encode("utf-8"), "application/json")
            except Exception as exc:
                self._send(500, json.dumps({"error": str(exc)}).encode(), "application/json")
        elif self.path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
        else:
            self._send(404, b"not found", "text/plain")


def main():
    ap = argparse.ArgumentParser(description="Nacho Command Center (read-only stack dashboard)")
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--open", action="store_true", help="open the default browser")
    ap.add_argument("--once", action="store_true", help="print one status snapshot and exit")
    args = ap.parse_args()

    if args.once:
        print(json.dumps(build_snapshot(), indent=2))
        return

    url = f"http://127.0.0.1:{args.port}"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        print(f"[nacho-cc] cannot bind {url}: {exc}", file=sys.stderr)
        sys.exit(1)

    server.daemon_threads = True
    print(f"[nacho-cc] Nacho Command Center → {url}  (Ctrl+C to stop)")
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[nacho-cc] stopped")


if __name__ == "__main__":
    main()