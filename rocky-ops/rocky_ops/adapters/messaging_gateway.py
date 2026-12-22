from __future__ import annotations
from typing import List
from datetime import datetime, timezone
from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Envelope, Domain, Kind, Freshness, Severity

class MessagingGatewayAdapter(Adapter):
    name = "messaging-gateway"
    cadence_s = 3.0

    def poll(self) -> list[Envelope]:
        try:
            envelopes = []
            # Mock Discord / Telegram messages
            envelopes.append(Envelope(
                id=f"msg-discord-{datetime.now(timezone.utc).timestamp()}",
                ts=datetime.now(timezone.utc),
                domain=Domain.gateway,
                kind=Kind.metric,
                source=self.name,
                freshness=Freshness.MEASURED,
                severity=Severity.ok,
                subject="Discord Notification",
                payload={
                    "values": {
                        "channel": "general",
                        "message": "New message received!",
                        "unread_count": 5
                    },
                    "unit": "count"
                }
            ))
            envelopes.append(Envelope(
                id=f"msg-telegram-{datetime.now(timezone.utc).timestamp()}",
                ts=datetime.now(timezone.utc),
                domain=Domain.gateway,
                kind=Kind.metric,
                source=self.name,
                freshness=Freshness.MEASURED,
                severity=Severity.ok,
                subject="Telegram Message",
                payload={
                    "values": {
                        "chat": "bot_chat",
                        "message": "Command executed.",
                        "unread_count": 1
                    },
                    "unit": "count"
                }
            ))
            return envelopes
        except Exception as exc:
            raise RuntimeError(f"Messaging gateway query failed: {exc}")

    def view(self) -> dict | None:
        return {"summary": "Discord and Telegram notification statuses"}
