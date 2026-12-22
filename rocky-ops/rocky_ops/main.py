"""rocky-ops backend — Phase 1: kanban visibility (doc 07 Phase 1, doc 08 §3).

Serves /api/health and /api/snapshot. The kanban adapter reads the Hermes
task board strictly read-only; any source failure degrades that subject to
UNAVAILABLE *with a reason* — the backend never fabricates data. SSE stream
and REST search arrive in Phase 2+ per docs 07/08.

Binding is 127.0.0.1 only (enforced by scripts/rocky_ops.bat and the uvicorn
invocation); LAN + token auth is a later phase (doc 07 Phase 6).
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI

from rocky_ops.adapters.base import Adapter
from rocky_ops.adapters.kanban import KanbanAdapter
from rocky_ops.adapters.nvidia_smi import NvidiaSmiAdapter
from rocky_ops.adapters.strata_metrics import StrataMetricsAdapter
from rocky_ops.adapters.spotify import SpotifyAdapter
from rocky_ops.adapters.home_assistant import HomeAssistantAdapter
from rocky_ops.adapters.messaging_gateway import MessagingGatewayAdapter
from rocky_ops.adapters.dev_tools_acp import DevToolsACPAdapter
from rocky_ops.adapters.voice_gateway import VoiceGatewayAdapter
from rocky_ops.db import init_db

APP_VERSION = "0.2.0-phase1"
DATA_DIR = Path(os.environ.get(
    "ROCKY_OPS_DATA",
    str(Path(__file__).resolve().parent.parent / "data"),
))
PID_FILE = DATA_DIR / "rocky_ops.pid"

#: Active adapters, in poll order. Phase 1 = kanban only; LLM/GPU/voice
#: adapters land in Phase 2+ (doc 07).
ADAPTERS: list[Adapter] = [KanbanAdapter(), NvidiaSmiAdapter(), StrataMetricsAdapter(), SpotifyAdapter(), HomeAssistantAdapter(), MessagingGatewayAdapter(), DevToolsACPAdapter(), VoiceGatewayAdapter()]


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
    """Backend self-health (doc 06 §3). Kanban adapter live in Phase 1."""
    return {
        "service": "rocky-ops",
        "version": APP_VERSION,
        "status": "ok",
        "phase": "1-kanban",
        "data_dir": str(DATA_DIR),
        "note": ("Kanban adapter active (read-only Hermes kanban.db); all "
                 "other telemetry subjects UNAVAILABLE until Phase 2+ "
                 "(doc 07/08)."),
    }


@app.get("/api/snapshot")
async def snapshot() -> dict:
    """One honest poll per adapter (doc 06 §1, §6).

    Each source reports its own status: ``ok`` with schema-strict envelopes
    (+ optional richer ``view``), or ``unavailable`` **with a reason**. The
    UI must render UNAVAILABLE subjects as such — never as zeros.
    """
    now = datetime.now(timezone.utc)
    sources: dict[str, dict] = {}
    for adapter in ADAPTERS:
        entry: dict = {"status": "unavailable", "reason": None,
                       "envelopes": [], "view": None}
        try:
            envs = adapter.poll()
            entry["envelopes"] = [e.model_dump(mode="json") for e in envs]
            entry["view"] = adapter.view()
            entry["status"] = "ok"
        except Exception as exc:  # noqa: BLE001 — degrade, never fabricate
            entry["reason"] = f"{type(exc).__name__}: {exc}"
        sources[adapter.name] = entry
    return {"ts": now.isoformat(), "sources": sources}