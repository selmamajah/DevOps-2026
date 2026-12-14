"""Koneksi database aplikasi (read-only user)."""
from __future__ import annotations

import os
from urllib.parse import quote_plus

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

_engine: Engine | None = None


def get_engine() -> Engine:
    """Buat (sekali) engine SQLAlchemy dari environment."""
    global _engine
    if _engine is None:
        user = os.getenv("DB_USER", "axon")
        password = quote_plus(os.getenv("DB_PASSWORD", ""))
        host = os.getenv("DB_HOST", "127.0.0.1")
        port = os.getenv("DB_PORT", "3307")
        name = os.getenv("DB_NAME", "classicmodels")
        url = f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"
        _engine = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)
    return _engine


def reset_engine() -> None:
    """Dipakai test untuk mengganti konfigurasi koneksi."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None
