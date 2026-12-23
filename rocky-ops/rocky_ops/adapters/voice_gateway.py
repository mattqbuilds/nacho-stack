"""Voice adapter — real health probes for XTTS and RVC (doc 06 §5).

No TTS text, speaker names or active-speaker claims. If a service is not
reachable, the adapter raises and the snapshot marks the source UNAVAILABLE
with the probe error; if only one is reachable, its subject is UNAVAILABLE
with a reason and the other is measured. A root-URL 200 without a health
document is reported as reachable-but-unverified, never as healthy.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import requests

from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Domain, Envelope, Freshness, Kind, Severity

DEFAULT_XTTS = "http://127.0.0.1:59720"
DEFAULT_RVC = "http://127.0.0.1:59721"


class VoiceGatewayAdapter(Adapter):
    name = "voice"
    cadence_s = 3.0

    def __init__(
        self,
        xtts_url: str | None = None,
        rvc_url: str | None = None,
    ) -> None:
        self.xtts_url = (xtts_url or os.environ.get("ROCKY_XTTS_URL") or DEFAULT_XTTS).rstrip("/")
        self.rvc_url = (rvc_url or os.environ.get("ROCKY_RVC_URL") or DEFAULT_RVC).rstrip("/")

    def _probe(self, label: str, url: str) -> tuple[bool, str, str]:
        """Return (reachable, verification, detail). verification is
        'health' or 'root_unverified'."""
        last_error = "no response"
        for path in ("/health", "/"):
            try:
                response = requests.get(f"{url}{path}", timeout=2)
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                continue
            if response.status_code == 200:
                detail = f"HTTP 200 {path}"
                try:
                    payload = response.json()
                except ValueError:
                    return True, "root_unverified", f"{detail} (non-JSON)"
                if isinstance(payload, dict):
                    detail += f" payload={payload}"
                return True, "health" if path == "/health" else "root_unverified", detail
            if path == "/health" and response.status_code in (404, 405):
                continue
            return False, "http_error", f"HTTP {response.status_code} {path}: {last_error}"
        return False, "unreachable", last_error

    def poll(self) -> list[Envelope]:
        now = datetime.now(timezone.utc)
        bucket = int(now.timestamp())
        checks = [
            ("xtts", self.xtts_url, "XTTS"),
            ("rvc", self.rvc_url, "RVC"),
        ]
        results = []
        for label, url, _ in checks:
            reachable, verification, detail = self._probe(label, url)
            results.append((label, url, reachable, verification, detail))
        if not any(item[2] for item in results):
            detail = "; ".join(
                f"{label}: {verif} ({detail})" for label, _, _, verif, detail in results
            )
            raise RuntimeError(f"XTTS/RVC unreachable: {detail}")

        envs: list[Envelope] = []
        for label, url, reachable, verification, detail in results:
            if reachable:
                state = "available" if verification == "health" else "reachable_unverified"
                envs.append(
                    Envelope(
                        id=f"voice.{label}:{bucket}",
                        ts=now,
                        domain=Domain.voice,
                        kind=Kind.state,
                        source=self.name,
                        freshness=Freshness.MEASURED,
                        subject=f"voice.{label}",
                        payload={"state": state, "phase": detail},
                    )
                )
            else:
                envs.append(
                    Envelope(
                        id=f"voice.{label}:{bucket}",
                        ts=now,
                        domain=Domain.voice,
                        kind=Kind.state,
                        source=self.name,
                        freshness=Freshness.UNAVAILABLE,
                        severity=Severity.warn,
                        subject=f"voice.{label}",
                        reason=detail,
                        payload={"state": "unavailable", "phase": detail},
                    )
                )
        return envs