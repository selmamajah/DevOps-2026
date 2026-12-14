"""Exporter terpisah agar /metrics dan /healthz hidup sejak container start.

Dijalankan oleh entrypoint container bersamaan dengan Streamlit. Metrik dari
proses Streamlit dibaca lewat mode multiprocess prometheus_client.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from wsgiref.simple_server import make_server

from prometheus_client import CollectorRegistry, make_wsgi_app, multiprocess

from app.observability import _QuietHandler, _ThreadingWSGIServer, db_ok

log = logging.getLogger("axon.exporter")


def _ping_loop(interval: int = 15) -> None:
    while True:
        db_ok()
        time.sleep(interval)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)
    metrics_app = make_wsgi_app(registry)

    class App:
        def __call__(self, environ, start_response):
            if environ.get("PATH_INFO") == "/healthz":
                ok = db_ok()
                status = "200 OK" if ok else "503 Service Unavailable"
                start_response(status, [("Content-Type", "application/json")])
                return [b'{"status":"ok"}' if ok else b'{"status":"db_unavailable"}']
            return metrics_app(environ, start_response)

    port = int(os.getenv("METRICS_PORT", "9102"))
    host = os.getenv("METRICS_HOST", "0.0.0.0")
    threading.Thread(target=_ping_loop, name="db-ping", daemon=True).start()
    server = make_server(host, port, App(), server_class=_ThreadingWSGIServer, handler_class=_QuietHandler)
    log.info("exporter listening on %s:%s", host, port)
    server.serve_forever()


if __name__ == "__main__":
    main()
