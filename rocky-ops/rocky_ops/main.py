"""rocky-ops backend — Phase 0 scaffold (doc 07 Phase 0, doc 08 §3).

Serves /api/health only. Adapters, SSE stream, and REST search arrive in
Phase 2+ per docs 07/08. Until then every telemetry subject is honestly
UNAVAILABLE — the backend never fabricates data.

Binding is 127.0.0.1 only (enforced by scripts/rocky_ops.bat and the uvicorn
invocation); LAN + token auth is a later phase (doc 07 Phase 6).
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from rocky_ops.db import init_db

APP_VERSION = "0.1.0-phase0"
DATA_DIR = Path(os.environ.get(
    "ROCKY_OPS_DATA",
    str(Path(__file__).resolve().parent.parent / "data"),
))
PID_FILE = DATA_DIR / "rocky_ops.pid"


@asynccontextmanager
async def lifespan(app: FastAPI):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    init_db(DATA_DIR / "rocky-ops.sqlite3")
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    try:
        yield
    finally:
        PID_FILE.unlink(missing_ok=True)


app = FastAPI(title="rocky-ops", version=APP_VERSION, lifespan=lifespan)


@app.get("/api/health")
async def health() -> dict:
    """Backend self-health (doc 06 §3). No adapters are active in Phase 0."""
    return {
        "service": "rocky-ops",
        "version": APP_VERSION,
        "status": "ok",
        "phase": "0-scaffold",
        "data_dir": str(DATA_DIR),
        "note": ("No adapters active yet; all telemetry subjects UNAVAILABLE "
                 "until Phase 2+ (doc 07/08)."),
    }