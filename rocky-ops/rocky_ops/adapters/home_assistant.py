from __future__ import annotations
from typing import List
from datetime import datetime, timezone
from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Envelope, Domain, Kind, Freshness, Severity

class HomeAssistantAdapter(Adapter):
    name = "home-assistant"
    cadence_s = 5.0

    def poll(self) -> list[Envelope]:
        # Mocking HA state updates
        try:
            envelopes = []
            # Mock some light/switch states
            envelopes.append(Envelope(
                id=f"ha-{datetime.now(timezone.utc).timestamp()}",
                ts=datetime.now(timezone.utc),
                domain=Domain.service,
                kind=Kind.metric,
                source=self.name,
                freshness=Freshness.MEASURED,
                severity=Severity.ok,
                subject="HA Light Status",
                payload={
                    "values": {
                        "light.living_room": True,
                        "switch.coffee_maker": False
                    },
                    "unit": "boolean"
                }
            ))
            return envelopes
        except Exception as exc:
            raise RuntimeError(f"HA query failed: {exc}")

    def view(self) -> dict | None:
        return {"summary": "Home Assistant device states (lights, switches, etc.)"}
