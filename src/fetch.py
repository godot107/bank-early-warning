"""Download the public inputs into data/raw/ (gitignored). Skips files that already exist.

    python src/fetch.py                  # failures + every quarter 2001Q1-2023Q4 + FRED context
    python src/fetch.py --quarters 4     # only the 4 most recent quarters (smoke test)
"""
from __future__ import annotations

import argparse
import io
import sys
import time
from datetime import date

import pandas as pd
import requests

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from sources import FIELDS, FRED_SERIES, LAST_OUTCOME_DATE, RAW, URLS, USER_AGENT, quarters  # noqa: E402

PAGE = 10_000
SESSION = requests.Session()
SESSION.headers["User-Agent"] = USER_AGENT


def _get_json(url: str, params: dict, tries: int = 4) -> dict:
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params, timeout=120)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            if i == tries - 1:
                raise
            wait = 5 * 2**i
            print(f"  retry in {wait}s ({e.__class__.__name__})", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError("unreachable")


def _paged(url: str, filters: str, fields: str, sort_by: str) -> pd.DataFrame:
    rows, offset = [], 0
    while True:
        js = _get_json(url, {"filters": filters, "fields": fields, "limit": PAGE, "offset": offset,
                             "sort_by": sort_by, "sort_order": "ASC", "format": "json"})
        batch = [r["data"] for r in js["data"]]
        rows += batch
        total = js["meta"]["total"]
        offset += len(batch)
        if not batch or offset >= total:
            break
    df = pd.DataFrame(rows)
    if len(df) != total:
        raise RuntimeError(f"expected {total} rows, got {len(df)} for {filters}")
    return df.drop(columns=["ID"], errors="ignore")


def fetch_quarter(q: date, force: bool = False) -> pd.DataFrame | None:
    out = RAW / "financials" / f"{q:%Y%m%d}.parquet"
    if out.exists() and not force:
        import pyarrow.parquet as pq
        if set(FIELDS) <= set(pq.read_schema(out).names):
            return None                     # cached and complete; a file missing newly added fields is re-fetched
    df = _paged(URLS["financials"], f"REPDTE:{q:%Y%m%d}", ",".join(FIELDS), "CERT")
    missing = set(FIELDS) - set(df.columns)
    if missing:
        raise RuntimeError(f"{q}: API did not return {sorted(missing)}")
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    return df


def fetch_failures(force: bool = False) -> pd.DataFrame:
    """All failures/assistance 1934-2023 (filter later). Names are kept only in this table."""
    out = RAW / "failures.parquet"
    if out.exists() and not force:
        return pd.read_parquet(out)
    fields = "CERT,NAME,CITYST,FAILDATE,FAILYR,RESTYPE,RESTYPE1,QBFASSET,QBFDEP,COST,CHCLASS1"
    df = _paged(URLS["failures"], f"FAILYR:[1934 TO {LAST_OUTCOME_DATE.year}]", fields, "FAILDATE")
    df["FAILDATE"] = pd.to_datetime(df["FAILDATE"], format="%m/%d/%Y")
    df = df[df["FAILDATE"] <= pd.Timestamp(LAST_OUTCOME_DATE)]
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    return df


def fetch_fred(force: bool = False) -> None:
    for sid in FRED_SERIES:
        out = RAW / "fred" / f"{sid}.csv"
        if out.exists() and not force:
            continue
        r = SESSION.get(URLS["fred_csv"].format(series=sid), timeout=60)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        if df.shape[1] != 2:
            raise RuntimeError(f"unexpected FRED CSV for {sid}: {df.columns.tolist()}")
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quarters", type=int, default=0, help="only the N most recent quarters (0 = all)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-fred", action="store_true")
    a = ap.parse_args()

    f = fetch_failures(a.force)
    fail = f[(f["RESTYPE"] == "FAILURE") & (f["FAILDATE"].dt.year >= 2001)]
    print(f"failures 2001-{LAST_OUTCOME_DATE.year}: {len(fail)}")
    qs = quarters()
    if a.quarters:
        qs = qs[-a.quarters:]
    for q in qs:
        df = fetch_quarter(q, a.force)
        print(f"{q}: {'cached' if df is None else f'{len(df):,} banks'}")
        if df is not None:
            time.sleep(0.5)
    if not a.no_fred:
        fetch_fred(a.force)
        print("FRED context series: ok")


if __name__ == "__main__":
    main()
