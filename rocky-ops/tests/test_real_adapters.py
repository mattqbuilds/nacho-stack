"""Phase 2 acceptance: real adapters emit measured values and degrade honestly.

No test asserts a constant throughput or a mock payload. Strata fixtures carry
the real /metrics shape (engine/live/requests), including idle tok_s=null.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from rocky_ops.adapters.frigate import FrigateAdapter
from rocky_ops.adapters.hermes_gateway import HermesGatewayAdapter
from rocky_ops.adapters.host_metrics import HostMetricsAdapter
from rocky_ops.adapters.nvidia_smi import NvidiaSmiAdapter
from rocky_ops.adapters.strata_metrics import StrataMetricsAdapter
from rocky_ops.adapters.voice_gateway import VoiceGatewayAdapter
from rocky_ops.envelope import Freshness, Kind, validate_payload


class FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_strata_emits_request_metrics_and_idle_tok_s(monkeypatch):
    metrics = {
        "engine": {
            "model": "qwen4-35b-a3b-compact",
            "max_context": 65536,
            "version": "0.1.89",
        },
        "live": {
            "state": "idle",
            "queued": 0,
            "prompt_tokens": 0,
            "generated": 0,
            "elapsed_s": 0.0,
            "tok_s": None,
            "tok_s_mean": None,
            "prefill_tok_s_mean": None,
        },
        "requests": [
            {
                "id": "req-1",
                "time": 1797984240.0,
                "duration_s": 95.4,
                "prompt_tokens": 9560,
                "engine_generated": 9699,
                "first_engine_token_s": 4.171,
                "decode_ms": 88102.2,
                "decode_tok_s": 106.3,
                "prompt_ms": 4149.4,
                "hit_rate": 0.962,
            }
        ],
    }
    health = {"status": "ok", "model": "qwen4-35b-a3b-compact", "loaded": True}

    def fake_get(url, timeout=None):
        if url.endswith("/health"):
            return FakeResponse(health)
        if url.endswith("/metrics"):
            return FakeResponse(metrics)
        raise AssertionError(url)

    monkeypatch.setattr("rocky_ops.adapters.strata_metrics.requests.get", fake_get)
    envs = StrataMetricsAdapter("http://strata.test").poll()

    assert not any(
        e.kind is Kind.metric
        and e.payload.get("values", {}).get("throughput") == 10.0
        for e in envs
    )

    request = next(e for e in envs if e.subject == "strata.llm.request")
    values = request.payload["values"]
    assert values["decode_tok_s"] == 106.3
    assert values["first_engine_token_s"] == 4.171
    assert values["duration_s"] == 95.4
    assert values["prompt_tokens"] == 9560
    assert values["context_utilization"] == pytest.approx(9560 / 65536)

    idle = next(e for e in envs if e.subject == "strata.llm.tok_s")
    assert idle.payload["state"] == "idle"
    assert "null" in idle.payload["phase"]

    for e in envs:
        validate_payload(e.kind, e.payload)


def test_strata_without_history_is_unavailable_with_reason(monkeypatch):
    metrics = {
        "engine": {"model": "m", "max_context": 8192},
        "live": {"state": "idle", "queued": 0, "tok_s": None},
        "requests": [],
    }
    monkeypatch.setattr(
        "rocky_ops.adapters.strata_metrics.requests.get",
        lambda url, timeout=None: FakeResponse(
            {"status": "ok", "loaded": True} if url.endswith("/health") else metrics
        ),
    )
    envs = StrataMetricsAdapter("http://strata.test").poll()
    no_history = next(e for e in envs if e.subject == "strata.llm.request")
    assert no_history.freshness is Freshness.UNAVAILABLE
    assert no_history.reason


def test_host_reports_sensors_or_reason(monkeypatch):
    class Mem:
        used = 21 * 1024**3
        total = 64 * 1024**3
        available = 40 * 1024**3

    class Swap:
        used = 0
        total = 16 * 1024**3

    monkeypatch.setattr("rocky_ops.adapters.host_metrics.psutil.cpu_percent", lambda interval=None: 12.5)
    monkeypatch.setattr(
        "rocky_ops.adapters.host_metrics.psutil.getloadavg", lambda: (1.0, 2.0, 3.0)
    )
    monkeypatch.setattr("rocky_ops.adapters.host_metrics.psutil.virtual_memory", lambda: Mem())
    monkeypatch.setattr("rocky_ops.adapters.host_metrics.psutil.swap_memory", lambda: Swap())
    monkeypatch.setattr(
        "rocky_ops.adapters.host_metrics.psutil.sensors_temperatures",
        lambda: {"k10temp": [type("E", (), {"label": "Tctl", "current": 51.7})()]},
    )

    envs = HostMetricsAdapter().poll()
    ram = next(e for e in envs if e.subject == "host.ram")
    assert ram.payload["values"]["ram_used_gb"] == pytest.approx(21.0)
    sensors = next(e for e in envs if e.subject == "host.sensors")
    assert sensors.freshness is Freshness.MEASURED
    assert sensors.payload["values"]["k10temp.Tctl"] == 51.7


def test_host_missing_sensors_are_unavailable_not_zero(monkeypatch):
    monkeypatch.setattr("rocky_ops.adapters.host_metrics.psutil.cpu_percent", lambda interval=None: 0.0)
    monkeypatch.setattr("rocky_ops.adapters.host_metrics.psutil.getloadavg", lambda: (0.0, 0.0, 0.0))
    monkeypatch.setattr(
        "rocky_ops.adapters.host_metrics.psutil.virtual_memory",
        lambda: type("M", (), {"used": 0, "total": 0, "available": 0})(),
    )
    monkeypatch.setattr(
        "rocky_ops.adapters.host_metrics.psutil.swap_memory",
        lambda: type("S", (), {"used": 0, "total": 0})(),
    )
    monkeypatch.setattr(
        "rocky_ops.adapters.host_metrics.psutil.sensors_temperatures", lambda: {}
    )
    envs = HostMetricsAdapter().poll()
    sensors = next(e for e in envs if e.subject == "host.sensors")
    assert sensors.freshness is Freshness.UNAVAILABLE
    assert sensors.reason


def test_nvidia_parses_two_gpus_and_power(monkeypatch):
    output = (
        "0,GeForce RTX 3060 Ti,16,3316,8192,33.34,35,240\n"
        "1,GeForce RTX 3060,0,11136,12288,41.56,23.75,170\n"
    )
    monkeypatch.setattr(
        "rocky_ops.adapters.nvidia_smi.subprocess.check_output", lambda *a, **k: output
    )
    envs = NvidiaSmiAdapter().poll()
    assert len(envs) == 4
    gpus = [e for e in envs if e.subject.startswith("gpu[") and "power" not in e.subject]
    assert len(gpus) == 2
    assert gpus[0].payload["values"]["utilization_percent"] == 16.0
    power = next(e for e in envs if e.subject == "gpu[0] GeForce RTX 3060 Ti power")
    assert power.payload["values"]["power_draw_w"] == 35.0


def test_nvidia_missing_power_is_unavailable(monkeypatch):
    output = "0,GeForce RTX 3060 Ti,16,3316,8192,33.34,N/A,N/A\n"
    monkeypatch.setattr(
        "rocky_ops.adapters.nvidia_smi.subprocess.check_output", lambda *a, **k: output
    )
    envs = NvidiaSmiAdapter().poll()
    power = next(e for e in envs if e.subject.endswith("power"))
    assert power.freshness is Freshness.UNAVAILABLE
    assert power.reason


def test_voice_both_down_raises_with_reason(monkeypatch):
    def fail(url, timeout=None):
        raise ConnectionError("connection refused")

    monkeypatch.setattr("rocky_ops.adapters.voice_gateway.requests.get", fail)
    with pytest.raises(RuntimeError, match="unreachable"):
        VoiceGatewayAdapter("http://xtts.test", "http://rvc.test").poll()


def test_voice_one_down_degrades_one_subject(monkeypatch):
    def fake_get(url, timeout=None):
        if url.startswith("http://xtts.test/health"):
            return FakeResponse({"status": "ok"})
        raise ConnectionError("connection refused")

    monkeypatch.setattr("rocky_ops.adapters.voice_gateway.requests.get", fake_get)
    envs = VoiceGatewayAdapter("http://xtts.test", "http://rvc.test").poll()
    xtts = next(e for e in envs if e.subject == "voice.xtts")
    rvc = next(e for e in envs if e.subject == "voice.rvc")
    assert xtts.payload["state"] == "available"
    assert rvc.freshness is Freshness.UNAVAILABLE
    assert rvc.reason


def test_hermes_gateway_reports_platform_failure(tmp_path: Path):
    state = {
        "pid": 1823,
        "gateway_state": "running",
        "code_version": "1.0.8",
        "platforms": {
            "discord": {"state": "fatal", "error_message": "token revoked"},
            "housemate": {"state": "connected"},
        },
        "active_work": None,
    }
    path = tmp_path / "gateway_state.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    envs = HermesGatewayAdapter(path).poll()
    gateway = next(e for e in envs if e.subject == "hermes.gateway")
    assert gateway.payload["state"] == "running"
    discord = next(e for e in envs if e.subject == "hermes.platform.discord")
    assert discord.payload["state"] == "fatal"
    assert discord.reason == "token revoked"
    idle = next(e for e in envs if e.subject == "hermes.active_work")
    assert idle.payload["state"] == "idle"


def test_frigate_down_raises(monkeypatch):
    def fail(url, timeout=None):
        raise ConnectionError("connection refused")

    monkeypatch.setattr("rocky_ops.adapters.frigate.requests.get", fail)
    with pytest.raises(RuntimeError, match="Frigate"):
        FrigateAdapter("http://frigate.test").poll()