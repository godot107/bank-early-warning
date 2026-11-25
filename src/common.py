"""Shared helpers: .env loading and Azure SQL (Entra ID via az login; no keys or passwords)."""
from __future__ import annotations

import hashlib
import os
import re
import time
from pathlib import Path
from urllib.parse import quote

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


# ------------------------------------------------------------------ links (Power BI bank detail, FDIC BankFind)
DETAIL_PAGE_KEY = "bank_detail"
BANKFIND = "https://banks.data.fdic.gov/bankfind-suite/bankfind/details/{cert}"   # FDIC public record (failed banks only)


def page_id(key: str) -> str:
    """Power BI page name (same formula as powerbi.vid("page", key)), so links can target a page without a lookup."""
    return hashlib.sha1(f"page|{key}".encode()).hexdigest()[:20]


def detail_url(report_url: str | None, bank_key: str | None, quarter: str | None = None) -> str | None:
    """Link to the report's bank-detail page filtered to one bank (pseudonym key or F<CERT> for failed banks) and,
    optionally, the quarter its red flags and loan book are shown for. Inputs are validated: nothing else gets in."""
    if not report_url or not bank_key or not re.fullmatch(r"[A-Z0-9]{1,12}", bank_key):
        return None
    f = f"bank_quarter/bank_key eq '{bank_key}'"
    if quarter and re.fullmatch(r"\d{4} Q[1-4]", quarter):
        f += f" and detail_quarter/quarter eq '{quarter}'"
    q = quote(f, safe="/'")
    return f"{report_url.rstrip('/')}/{page_id(DETAIL_PAGE_KEY)}?filter={q}"


def fdic_url(bank_key: str | None) -> str | None:
    """BankFind record for a FAILED bank (bank_key F<CERT>). Survivors get none: their identity stays private."""
    m = re.fullmatch(r"F(\d{1,7})", bank_key or "")
    return BANKFIND.format(cert=m.group(1)) if m else None
