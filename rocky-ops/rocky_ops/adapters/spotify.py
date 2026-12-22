from __future__ import annotations
from typing import List
from datetime import datetime, timezone
from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Envelope, Domain, Kind, Freshness, Severity

class SpotifyAdapter(Adapter):
    name = "spotify"
    cadence_s = 10.0

    def poll(self) -> list[Envelope]:
        # Mocking Spotify API call
        # In real usage, this would use spotipy or requests with OAuth2 tokens
        try:
            envelopes = []
            # Mock playback info
            envelopes.append(Envelope(
                id=f"spotify-{datetime.now(timezone.utc).timestamp()}",
                ts=datetime.now(timezone.utc),
                domain=Domain.service,
                kind=Kind.metric,
                source=self.name,
                freshness=Freshness.MEASURED,
                severity=Severity.ok,
                subject="Spotify Playback",
                payload={
                    "values": {
                        "track": "Mock Track",
                        "artist": "Mock Artist",
                        "progress_ms": 12345,
                        "active": True
                    },
                    "unit": "ms"
                }
            ))
            return envelopes
        except Exception as exc:
            raise RuntimeError(f"Spotify query failed: {exc}")

    def view(self) -> dict | None:
        return {"summary": "Spotify active playback and library status"}
