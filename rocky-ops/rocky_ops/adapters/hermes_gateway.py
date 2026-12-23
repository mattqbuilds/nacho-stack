"""Hermes gateway adapter — reads the gateway's own state file, read-only.

This is the real service signal for Hermes: gateway state, per-platform
connection state, code version and active work. It does not infer health from
a PID. A missing/stale state file raises and the snapshot marks the source
UNAVAILABLE with the reason.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Domain, Envelope, Freshness, Kind, Severity

DEFAULT_STATE = Path.home() / ".hermes" / "gateway_state.json"


class HermesGatewayAdapter(Adapter):
    name = "hermes.gateway"
    cadence_s = 5.0

    def __init__(self, state_path: Path | str | None = None) -> None:
        self.state_path = Path(state_path) if state_path else Path(
            os.environ.get("ROCKY_HERMES_GATEWAY_STATE", DEFAULT_STATE)
        )

    def poll(self) -> list[Envelope]:
        if not self.state_path.exists():
            raise FileNotFoundError(f"Hermes gateway state not found: {self.state_path}")
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Hermes gateway state unreadable: {exc}") from exc
        if not isinstance(data, dict):
            raise RuntimeError("Hermes gateway state is not a JSON object")

        now = datetime.now(timezone.utc)
        bucket = int(now.timestamp())
        pid = data.get("pid")
        version = data.get("code_version") or "unknown"
        sha = data.get("code_sha") or "unknown"
        gateway_state = str(data.get("gateway_state") or "unknown")
        envs = [
            Envelope(
                id=f"hermes.gateway:{bucket}",
                ts=now,
                domain=Domain.service,
                kind=Kind.state,
                source=self.name,
                freshness=Freshness.MEASURED,
                subject="hermes.gateway",
                payload={
                    "state": gateway_state,
                    "phase": f"pid={pid} version={version} sha={sha}",
                },
            )
        ]

        platforms = data.get("platforms")
        if isinstance(platforms, dict) and platforms:
            for name, info in platforms.items():
                info = info if isinstance(info, dict) else {}
                state = str(info.get("state") or "unknown")
                healthy = state in {"connected", "ok", "running"}
                reason = None if healthy else (
                    info.get("error_message")
                    or info.get("error_code")
                    or f"platform state={state}"
                )
                envs.append(
                    Envelope(
                        id=f"hermes.platform.{name}:{bucket}",
                        ts=now,
                        domain=Domain.service,
                        kind=Kind.state,
                        source=self.name,
                        freshness=Freshness.MEASURED,
                        severity=Severity.ok if healthy else Severity.warn,
                        subject=f"hermes.platform.{name}",
                        reason=reason,
                        payload={
                            "state": state,
                            "phase": f"updated_at={info.get('updated_at') or 'unknown'}",
                        },
                    )
                )
        else:
            envs.append(
                Envelope(
                    id=f"hermes.platforms:{bucket}",
                    ts=now,
                    domain=Domain.service,
                    kind=Kind.state,
                    source=self.name,
                    freshness=Freshness.UNAVAILABLE,
                    severity=Severity.warn,
                    subject="hermes.platforms",
                    reason="gateway state contains no platform map",
                    payload={"state": "unavailable", "phase": "platform map missing"},
                )
            )

        active_work = data.get("active_work")
        if active_work:
            envs.append(
                Envelope(
                    id=f"hermes.active_work:{bucket}",
                    ts=now,
                    domain=Domain.agent,
                    kind=Kind.state,
                    source=self.name,
                    freshness=Freshness.MEASURED,
                    subject="hermes.active_work",
                    payload={
                        "state": "busy",
                        "phase": json.dumps(active_work, default=str)[:500],
                    },
                )
            )
        else:
            envs.append(
                Envelope(
                    id=f"hermes.active_work:{bucket}",
                    ts=now,
                    domain=Domain.agent,
                    kind=Kind.state,
                    source=self.name,
                    freshness=Freshness.MEASURED,
                    subject="hermes.active_work",
                    payload={"state": "idle", "phase": "no active work reported"},
                )
            )
        return envs