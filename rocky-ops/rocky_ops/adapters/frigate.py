"""Frigate adapter — real NVR service health (doc 06 §5).

Probes Frigate's own `/api/status`. A missing service raises and the snapshot
reports UNAVAILABLE with the reason; no camera names or events are invented.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import requests

from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Domain, Envelope, Freshness, Kind, Severity

DEFAULT_URL = "http://127.0.0.1:5000"


class FrigateAdapter(Adapter):
    name = "frigate"
    cadence_s = 10.0

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or os.environ.get("ROCKY_FRIGATE_URL") or DEFAULT_URL).rstrip("/")

    def poll(self) -> list[Envelope]:
        try:
            response = requests.get(f"{self.base_url}/api/status", timeout=3)
            response.raise_for_status()
            data: Any = response.json()
        except Exception as exc:
            raise RuntimeError(f"Frigate /api/status unavailable: {exc}") from exc
        if not isinstance(data, dict):
            raise RuntimeError("Frigate /api/status returned non-object JSON")

        now = datetime.now(timezone.utc)
        cameras = data.get("cameras")
        camera_count = len(cameras) if isinstance(cameras, dict) else 0
        return [
            Envelope(
                id=f"frigate:{int(now.timestamp())}",
                ts=now,
                domain=Domain.service,
                kind=Kind.state,
                source=self.name,
                freshness=Freshness.MEASURED,
                subject="frigate",
                payload={
                    "state": "ok",
                    "phase": f"http=200 cameras={camera_count}",
                },
            )
        ]