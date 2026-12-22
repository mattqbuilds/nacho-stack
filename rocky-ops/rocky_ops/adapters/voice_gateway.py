from __future__ import annotations
from typing import List
from datetime import datetime, timezone
from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Envelope, Domain, Kind, Freshness, Severity

class VoiceGatewayAdapter(Adapter):
    name = "voice-gateway"
    cadence_s = 2.0

    def poll(self) -> list[Envelope]:
        try:
            # Mock Google Meet / Voice transcription
            envelopes = []
            envelopes.append(Envelope(
                id=f"voice-{datetime.now(timezone.utc).timestamp()}",
                ts=datetime.now(timezone.utc),
                domain=Domain.voice,
                kind=Kind.metric,
                source=self.name,
                freshness=Freshness.MEASURED,
                severity=Severity.ok,
                subject="Google Meet Live Speech",
                payload={
                    "values": {
                        "transcription": "Sample transcription text...",
                        "active_speaker": "User 1",
                        "volume_level": 0.8
                    },
                    "unit": "text"
                }
            ))
            return envelopes
        except Exception as exc:
            raise RuntimeError(f"Voice gateway query failed: {exc}")

    def view(self) -> dict | None:
        return {"summary": "Google Meet live speech transcription status"}
