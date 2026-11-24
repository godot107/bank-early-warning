"""Load the dashboard tables into Azure SQL (schema ews; sql/001_ews.sql) with Arrow bulk copy.

    python src/load_sql.py            # apply schema, reload every ews table
    python src/load_sql.py --schema   # schema only
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, connect_sql  # noqa: E402
from sources import PROCESSED, REPORTS  # noqa: E402


def run_script(conn, path: Path) -> None:
    conn.autocommit = True        # full-text DDL cannot run inside a transaction
    cur = conn.cursor()
    for batch in re.split(r"^\s*GO\s*$", path.read_text(), flags=re.M | re.I):
        if batch.strip():
            cur.execute(batch)
    conn.autocommit = False


def bulk(conn, table: str, df: pd.DataFrame) -> None:
    cur = conn.cursor()
    cur.execute(f"TRUNCATE TABLE {table}" if table != "ews.passage" else f"DELETE FROM {table}")
    conn.commit()
    df = df.astype({c: "object" for c in df.columns if str(df[c].dtype) in ("string", "str")})
    t = pa.Table.from_pandas(df, preserve_index=False)
    r = cur.bulkcopy_arrow(table, t, batch_size=20000, timeout=600, column_mappings=list(df.columns), keep_nulls=True)
    conn.commit()
    print(f"{table:20} {r['rows_copied']:8,} rows  {r.get('rows_per_second', 0):,.0f} rows/s")


def metrics_frame() -> pd.DataFrame:
    res = json.loads((REPORTS / "score_backtest.json").read_text())
    return pd.DataFrame([{"period": p, "score": s, **m} for p, d in res.items() for s, m in d.items()])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--schema", action="store_true")
    a = ap.parse_args()
    conn = connect_sql()
    run_script(conn, ROOT / "sql" / "001_ews.sql")
    if a.schema:
        return
    bq = pd.read_parquet(PROCESSED / "bank_quarter.parquet")
    bq["report_date"] = pd.to_datetime(bq["report_date"]).dt.date
    bulk(conn, "ews.bank_quarter", bq)
    bulk(conn, "ews.flag", pd.read_parquet(PROCESSED / "flags.parquet")[["bq", "flag_id", "severity"]])
    bulk(conn, "ews.kpi", pd.read_parquet(PROCESSED / "kpi_catalog.parquet"))
    bulk(conn, "ews.metric", metrics_frame())
    bulk(conn, "ews.passage", pd.read_parquet(PROCESSED / "passages.parquet")[["source_key", "title", "url", "page", "text"]])


if __name__ == "__main__":
    main()
