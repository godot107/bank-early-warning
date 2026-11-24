"""Shared helpers: .env loading and Azure SQL (Entra ID via az login; no keys or passwords)."""
from __future__ import annotations

import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_env(path: Path = ROOT / ".env") -> None:
    """Load KEY=VALUE lines (doesn't override the shell). .env is gitignored."""
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def conn_str() -> str:
    load_env()
    return (f"Server=tcp:{os.environ['SQL_SERVER']},1433;Database={os.environ['SQL_DATABASE']};"
            "Encrypt=yes;TrustServerCertificate=no;Authentication=ActiveDirectoryDefault")


def connect_sql(retries: int = 8, wait: int = 15):
    """The free-offer database auto-pauses when idle; the first connection wakes it and can time out."""
    import mssql_python

    for attempt in range(retries):
        try:
            return mssql_python.connect(conn_str())
        except mssql_python.exceptions.OperationalError:
            if attempt == retries - 1:
                raise
            print(f"SQL not reachable yet (auto-paused database resuming?): retry {attempt + 1}/{retries - 1}")
            time.sleep(wait)
