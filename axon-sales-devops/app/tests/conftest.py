"""Fixture: muat .env repo dan arahkan test ke DB loopback."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

os.environ.setdefault("DB_HOST", "127.0.0.1")
os.environ.setdefault("DB_PORT", "3307")
os.environ.setdefault("DB_USER", "axon")
os.environ.setdefault("DB_NAME", "classicmodels")
