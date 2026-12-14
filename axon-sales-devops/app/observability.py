"""Health endpoint dan metrik Prometheus untuk aplikasi."""
from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import contextmanager
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from prometheus_client import Counter, Gauge, Histogram, make_wsgi_app
from sqlalchemy import text

from .db import get_engine

log = logging.getLogger("axon.metrics")

PAGE_VIEWS = Counter("axon_page_views_total", "Jumlah tampilan halaman", ["page"])
QUERY_DURATION = Histogram(
    "axon_query_duration_seconds",
    "Durasi query dashboard",
    ["query"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
QUERY_ERRORS = Counter("axon_query_errors_total", "Query yang gagal", ["query"])
DB_UP = Gauge("axon_db_up", "1 bila database dapat diakses", multiprocess_mode="max")
ROWS_RETURNED = Gauge(
    "axon_rows_returned", "Baris terakhir yang dikembalikan", ["page"], multiprocess_mode="max"
)

_metrics_app = make_wsgi_app()
_server = None
_port: int | None = None


def db_ok() -> bool:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        DB_UP.set(1)
        return True
    except Exception:  # noqa: BLE001 - health tidak boleh melempar
        DB_UP.set(0)
        return False


class _HealthApp:
    """Sajikan /metrics dari prometheus_client dan /healthz dengan cek DB."""

    def __call__(self, environ, start_response):
        if environ.get("PATH_INFO") == "/healthz":
            ok = db_ok()
            status = "200 OK" if ok else "503 Service Unavailable"
            body = b'{"status":"ok"}' if ok else b'{"status":"db_unavailable"}'
            start_response(status, [("Content-Type", "application/json")])
            return [body]
        return _metrics_app(environ, start_response)


class _ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, fmt, *args):  # noqa: A003
        return


def _ping_loop(interval: int = 15) -> None:
    while True:
        db_ok()
        time.sleep(interval)


def start_exporter(port: int | None = None, host: str | None = None) -> int:
    """Jalankan exporter di thread daemon. Kembalikan port yang dipakai."""
    global _server, _port
    if _server is not None and _port is not None:
        return _port
    port = int(port if port is not None else os.getenv("METRICS_PORT", "9102"))
    host = host or os.getenv("METRICS_HOST", "0.0.0.0")
    try:
        server = make_server(
            host, port, _HealthApp(), server_class=_ThreadingWSGIServer, handler_class=_QuietHandler
        )
    except OSError as exc:  # port sibuk: app tetap jalan
        log.error("metrics exporter gagal bind %s:%s (%s)", host, port, exc)
        return -1
    _server = server
    _port = server.server_port
    threading.Thread(target=server.serve_forever, name="metrics-http", daemon=True).start()
    threading.Thread(target=_ping_loop, name="db-ping", daemon=True).start()
    log.info("metrics exporter listening on %s:%s", host, _port)
    return _port


def stop_exporter() -> None:
    global _server, _port
    if _server is not None:
        _server.shutdown()
        _server.server_close()
        _server = None
        _port = None


@contextmanager
def track_query(name: str):
    start = time.perf_counter()
    try:
        yield
    except Exception:
        QUERY_ERRORS.labels(query=name).inc()
        raise
    finally:
        QUERY_DURATION.labels(query=name).observe(time.perf_counter() - start)


def page_view(page: str) -> None:
    PAGE_VIEWS.labels(page=page).inc()
