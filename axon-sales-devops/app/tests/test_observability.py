"""Test health endpoint dan metrik Prometheus."""
from __future__ import annotations

import urllib.error
import urllib.request

import pytest

from app import observability


@pytest.fixture(scope="module")
def metrics_port() -> int:
    port = observability.start_exporter(port=0, host="127.0.0.1")
    assert port > 0
    yield port
    observability.stop_exporter()


def _get(port: int, path: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def test_healthz_ok(metrics_port: int) -> None:
    status, body = _get(metrics_port, "/healthz")
    assert status == 200
    assert "ok" in body


def test_metrics_endpoint(metrics_port: int) -> None:
    status, body = _get(metrics_port, "/metrics")
    assert status == 200
    assert "axon_db_up" in body
    assert "axon_page_views_total" in body


def test_healthz_fails_when_db_down(metrics_port: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(observability, "db_ok", lambda: False)
    status, body = _get(metrics_port, "/healthz")
    assert status == 503
    assert "db_unavailable" in body


def test_track_query_records_error() -> None:
    before = observability.QUERY_ERRORS.labels(query="test")._value.get()
    with pytest.raises(RuntimeError):
        with observability.track_query("test"):
            raise RuntimeError("boom")
    after = observability.QUERY_ERRORS.labels(query="test")._value.get()
    assert after == before + 1
