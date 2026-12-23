"""rocky-ops backend — Phase 2: real telemetry adapters (doc 07 Phase 2).

Serves /api/health and /api/snapshot. Every adapter polls a real source and
emits schema-strict envelopes. A source failure degrades that subject to
UNAVAILABLE/STALE with a reason; the backend never fabricates data. The fake
placeholders (Spotify/HA/DevTools/messaging) are intentionally NOT registered:
they have no configured local integration, and a constant would be a lie.

Binding is 127.0.0.1 only. LAN + token auth is a later phase (doc 07 Phase 6).
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI

from rocky_ops.adapters.base import Adapter
from rocky_ops.adapters.frigate import FrigateAdapter
from rocky_ops.adapters.hermes_agent import HermesAgentAdapter
from rocky_ops.adapters.hermes_gateway import HermesGatewayAdapter
from rocky_ops.adapters.host_metrics import HostMetricsAdapter
from rocky_ops.adapters.kanban import KanbanAdapter
from rocky_ops.adapters.nvidia_smi import NvidiaSmiAdapter
from rocky_ops.adapters.strata_metrics import StrataMetricsAdapter
from rocky_ops.adapters.voice_gateway import VoiceGatewayAdapter
from rocky_ops.db import init_db
from rocky_ops.envelope import Freshness

APP_VERSION = "0.4.0-phase3-agent-lifecycle"
DATA_DIR = Path(os.environ.get(
    "ROCKY_OPS_DATA",
    str(Path(__file__).resolve().parent.parent / "data"),
))
PID_FILE = DATA_DIR / "rocky_ops.pid"

#: Active adapters, in poll order. All are real probes or read-only DB/gateway
#: readers. Placeholder adapters that would need credentials or local services
#: are deliberately absent (see README).
ADAPTERS: list[Adapter] = [
    KanbanAdapter(),
    HostMetricsAdapter(),
    NvidiaSmiAdapter(),
    StrataMetricsAdapter(),
    VoiceGatewayAdapter(),
    HermesGatewayAdapter(),
    HermesAgentAdapter(),
    FrigateAdapter(),
]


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


def _source_status(envs: list) -> tuple[str, str | None]:
    """ok / partial / unavailable. UNAVAILABLE and STALE envelopes make the
    source partial (some subjects measured, some not) — never silently ok."""
    degraded = [e for e in envs if e.freshness in (Freshness.UNAVAILABLE, Freshness.STALE)]
    if not degraded:
        return "ok", None
    reasons = [e.reason for e in degraded if e.reason]
    return "partial", reasons[0] if reasons else "source contains UNAVAILABLE/STALE subjects"


@app.get("/api/health")
async def health() -> dict:
    """Backend self-health (doc 06 §3)."""
    return {
        "service": "rocky-ops",
        "version": APP_VERSION,
        "status": "ok",
        "phase": "3-agent-lifecycle",
        "data_dir": str(DATA_DIR),
        "adapters": [a.name for a in ADAPTERS],
        "note": ("Real adapters: kanban, host, nvidia-smi, strata_metrics, voice "
                 "(XTTS/RVC probes), hermes.gateway, hermes.agent (OTel spans + "
                 "session store), frigate. Unconfigured or unreachable subjects "
                 "degrade to UNAVAILABLE/STALE with a reason; no mock telemetry. "
                 "Agent lifecycle is projected from real spans; tool calls are "
                 "not treated as completed tasks without verification."),
    }


@app.get("/api/snapshot")
async def snapshot() -> dict:
    """One honest poll per adapter (doc 06 §1, §6).

    Each source reports ok / partial / unavailable with envelopes and a reason.
    The UI must render UNAVAILABLE subjects as such — never as zeros.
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
            entry["status"], entry["reason"] = _source_status(envs)
        except Exception as exc:  # noqa: BLE001 — degrade, never fabricate
            entry["reason"] = f"{type(exc).__name__}: {exc}"
        sources[adapter.name] = entry
    return {"ts": now.isoformat(), "sources": sources}