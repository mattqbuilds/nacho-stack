"""Strata LLM adapter — live engine state and the most recent request (doc 06 §5).

Reads the real Strata `/health` and `/metrics` JSON. It never emits a constant
throughput: idle `tok_s` is null in the source and stays null here. Request
latency, TTFT, decode throughput and context utilization come from the latest
completed request, so the UI can distinguish "idle" from "slow".
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import requests

from rocky_ops.adapters.base import Adapter
from rocky_ops.envelope import Domain, Envelope, Freshness, Kind, Severity

DEFAULT_URL = "http://127.0.0.1:8080"


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _pick(source: dict, *keys: str) -> Any:
    for key in keys:
        if key in source and source[key] is not None:
            return source[key]
    return None


class StrataMetricsAdapter(Adapter):
    name = "strata_metrics"
    cadence_s = 1.0

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or os.environ.get("ROCKY_STRATA_URL") or DEFAULT_URL).rstrip("/")

    def _get(self, path: str) -> dict:
        try:
            response = requests.get(f"{self.base_url}{path}", timeout=2)
            response.raise_for_status()
            data = response.json()
        except Exception as exc:
            raise RuntimeError(f"Strata {path} unavailable: {exc}") from exc
        if not isinstance(data, dict):
            raise RuntimeError(f"Strata {path} returned non-object JSON")
        return data

    def poll(self) -> list[Envelope]:
        health = self._get("/health")
        metrics = self._get("/metrics")
        now = datetime.now(timezone.utc)
        bucket = int(now.timestamp())

        engine = metrics.get("engine") if isinstance(metrics.get("engine"), dict) else {}
        live = metrics.get("live") if isinstance(metrics.get("live"), dict) else {}
        requests_log = metrics.get("requests")
        if not isinstance(requests_log, list):
            requests_log = []

        model = str(engine.get("model") or health.get("model") or "unknown")
        max_context = _num(engine.get("max_context") or engine.get("context"))
        loaded = bool(health.get("loaded", engine.get("loaded", False)))
        envs: list[Envelope] = []

        envs.append(
            Envelope(
                id=f"strata.engine:{bucket}",
                ts=now,
                domain=Domain.llm,
                kind=Kind.state,
                source=self.name,
                freshness=Freshness.MEASURED,
                subject="strata.engine",
                payload={
                    "state": "loaded" if loaded else "not_loaded",
                    "phase": f"model={model} max_context={int(max_context) if max_context else 'unknown'}",
                },
                reason=None if loaded else "/health reports loaded=false",
            )
        )

        engine_values: dict[str, float] = {}
        if max_context is not None:
            engine_values["max_context"] = max_context
        for key in ("vram_free_mib", "arena_mib", "kv_resident"):
            value = _num(engine.get(key))
            if value is not None:
                engine_values[key] = value
        if engine_values:
            envs.append(
                Envelope(
                    id=f"strata.engine.metrics:{bucket}",
                    ts=now,
                    domain=Domain.llm,
                    kind=Kind.metric,
                    source=self.name,
                    freshness=Freshness.MEASURED,
                    subject="strata.engine.metrics",
                    payload={"values": engine_values, "unit": "tokens/MiB"},
                )
            )

        live_values: dict[str, float] = {}
        for key in ("queued", "prompt_tokens", "generated", "elapsed_s"):
            value = _num(live.get(key))
            if value is not None:
                live_values[key] = value
        for key in ("tok_s", "tok_s_mean", "prefill_tok_s_mean"):
            value = _num(live.get(key))
            if value is not None:
                live_values[key] = value
        if live_values:
            envs.append(
                Envelope(
                    id=f"strata.live:{bucket}",
                    ts=now,
                    domain=Domain.llm,
                    kind=Kind.metric,
                    source=self.name,
                    freshness=Freshness.MEASURED,
                    subject="strata.llm.live",
                    payload={"values": live_values, "unit": "mixed"},
                )
            )
        else:
            envs.append(
                Envelope(
                    id=f"strata.live:{bucket}",
                    ts=now,
                    domain=Domain.llm,
                    kind=Kind.state,
                    source=self.name,
                    freshness=Freshness.UNAVAILABLE,
                    severity=Severity.warn,
                    subject="strata.llm.live",
                    reason="/metrics live object has no numeric fields",
                    payload={"state": "unavailable", "phase": "live metrics missing"},
                )
            )

        if live.get("tok_s") is None:
            envs.append(
                Envelope(
                    id=f"strata.tok_s:{bucket}",
                    ts=now,
                    domain=Domain.llm,
                    kind=Kind.state,
                    source=self.name,
                    freshness=Freshness.MEASURED,
                    subject="strata.llm.tok_s",
                    payload={
                        "state": "idle",
                        "phase": "no active generation; Strata tok_s is null (not zero)",
                    },
                )
            )

        if requests_log:
            last = max(
                (r for r in requests_log if isinstance(r, dict)),
                key=lambda r: _num(r.get("time")) or 0.0,
                default=None,
            )
            if last is not None:
                request_values: dict[str, float] = {}
                for key in ("decode_tok_s", "first_engine_token_s", "duration_s", "prompt_ms"):
                    value = _num(last.get(key))
                    if value is not None:
                        request_values[key] = value
                if "first_engine_token_s" in request_values:
                    request_values["ttft_s"] = request_values["first_engine_token_s"]
                for key in ("prompt_tokens", "output_tokens", "engine_generated", "hit_rate"):
                    value = _num(last.get(key))
                    if value is not None:
                        request_values[key] = value
                if max_context:
                    prompt_tokens = _num(last.get("prompt_tokens"))
                    if prompt_tokens is not None:
                        request_values["context_utilization"] = prompt_tokens / max_context
                if request_values:
                    envs.append(
                        Envelope(
                            id=f"strata.request:{bucket}",
                            ts=now,
                            domain=Domain.llm,
                            kind=Kind.metric,
                            source=self.name,
                            freshness=Freshness.MEASURED,
                            subject="strata.llm.request",
                            payload={"values": request_values, "unit": "mixed"},
                        )
                    )
        else:
            envs.append(
                Envelope(
                    id=f"strata.request:{bucket}",
                    ts=now,
                    domain=Domain.llm,
                    kind=Kind.state,
                    source=self.name,
                    freshness=Freshness.UNAVAILABLE,
                    severity=Severity.info,
                    subject="strata.llm.request",
                    reason="metrics requests history is empty",
                    payload={"state": "no_history", "phase": "no completed request recorded"},
                )
            )
        return envs