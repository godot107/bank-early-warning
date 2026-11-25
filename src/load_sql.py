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
    return pd.DataFrame([{"period": p, "score": s, **m} for p, d in res.items() if p != "calibration"
                         for s, m in d.items()])


def calibration_frame() -> pd.DataFrame:
    """Expected (sum of calibrated probabilities) vs observed failures and DIF cost, by year and period."""
    c = json.loads((REPORTS / "score_backtest.json").read_text())["calibration"]
    rows = [{"period": p, "expected_failure_rows": v["expected_failures_rows"], "observed_failure_rows": v["observed_failures_rows"],
             "brier": v["brier"], "brier_base_rate": v["brier_base_rate"], "expected_cost_bn": None, "actual_cost_bn": None}
            for p, v in c["by_period"].items()]
    cost = c["dif_cost_bn_avg_quarter"]
    rows += [{"period": str(y), "expected_failure_rows": v["expected"], "observed_failure_rows": v["observed"],
              "brier": None, "brier_base_rate": None, "expected_cost_bn": cost.get(y, cost.get(int(y), {})).get("expected"),
              "actual_cost_bn": cost.get(y, cost.get(int(y), {})).get("actual")} for y, v in c["by_year"].items()]
    return pd.DataFrame(rows)


def main_args(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--schema", action="store_true", help="schema only")
    ap.add_argument("--no-schema", action="store_true",
                    help="data only (the pipeline's job identity: schema changes are a deployment step, run as the operator)")
    a = ap.parse_args(argv)
    conn = connect_sql()
    if not a.no_schema:
        run_script(conn, ROOT / "sql" / "001_ews.sql")
    if a.schema:
        return
    bq = pd.read_parquet(PROCESSED / "bank_quarter.parquet")
    bq["report_date"] = pd.to_datetime(bq["report_date"]).dt.date
    bulk(conn, "ews.bank_quarter", bq)
    bulk(conn, "ews.flag", pd.read_parquet(PROCESSED / "flags.parquet")[["bq", "flag_id", "severity", "value", "threshold"]])
    bulk(conn, "ews.kpi", pd.read_parquet(PROCESSED / "kpi_catalog.parquet"))
    bulk(conn, "ews.metric", metrics_frame())
    bulk(conn, "ews.calibration", calibration_frame())
    bulk(conn, "ews.passage", pd.read_parquet(PROCESSED / "passages.parquet")[["source_key", "title", "url", "page", "text"]])


def main() -> None:
    main_args()


if __name__ == "__main__":
    main()
