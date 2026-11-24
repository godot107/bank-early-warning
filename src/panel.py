"""Build the bank-quarter panel: Call Report fields -> ratios (features) + forward-looking failure label.

    python src/panel.py        # data/raw -> data/processed/panel.parquet

Label (per bank-quarter row, keyed by CERT + REPDTE):
    available = REPDTE + REPORT_LAG_DAYS          (when an outsider could first read the report)
    y = 1 if the bank FAILED in (available, available + HORIZON_DAYS]
Rows are dropped when the bank failed on or before `available` (too late to warn) and when the outcome
window runs past LAST_OUTCOME_DATE (label unknown inside the study scope).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sources import (FAILURE_RESTYPE, HORIZON_DAYS, LAST_OUTCOME_DATE, PROCESSED, RAW,  # noqa: E402
                     REPORT_LAG_DAYS)

# Model feature groups. "credit" = classic CAMELS-style proxies (2008-era failures);
# "rate_liquidity" = the 2023 mechanism (unrealized securities losses + uninsured, runnable funding).
CREDIT_FEATURES = [
    "log_assets", "equity_ratio", "leverage_ratio", "npl_ratio", "texas_ratio", "reserve_coverage",
    "past_due_30_89", "nonaccrual_assets", "nco_rate", "roa", "nim", "cost_of_funds",
    "construction_share", "cre_share", "cre_to_capital", "loans_to_assets",
    "loan_growth_1y", "asset_growth_3y", "brokered_share", "noncore_share", "fhlb_share",
]
RATE_LIQUIDITY_FEATURES = [
    "liquid_assets", "uninsured_share", "securities_share", "unrealized_loss_assets",
    "unrealized_loss_equity", "htm_adjusted_equity", "uninsured_coverage",
]
ALL_FEATURES = CREDIT_FEATURES + RATE_LIQUIDITY_FEATURES


def _div(a, b):
    a = pd.to_numeric(a, errors="coerce").astype(float)
    b = pd.to_numeric(b, errors="coerce").astype(float)
    return (a / b.where(b != 0)).replace([np.inf, -np.inf], np.nan)


def _to_capital(num, capital, cap):
    """num / capital, where capital <= 0 means the cushion is gone: riskiest value (cap), not a
    negative number that would read as 'safe'."""
    num = pd.to_numeric(num, errors="coerce").astype(float)
    capital = pd.to_numeric(capital, errors="coerce").astype(float)
    r = _div(num, capital).clip(upper=cap)
    return r.mask(capital <= 0, np.where(num > 0, cap, 0.0))


def load_financials(raw: Path = RAW) -> pd.DataFrame:
    files = sorted((raw / "financials").glob("*.parquet"))
    if not files:
        raise SystemExit("no data/raw/financials/*.parquet - run src/fetch.py first")
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    df["REPDTE"] = pd.to_datetime(df["REPDTE"].astype(str), format="%Y%m%d")
    return df.sort_values(["CERT", "REPDTE"]).reset_index(drop=True)


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """Ratios from raw Call Report fields. Input must be sorted by CERT, REPDTE (for growth terms)."""
    d = df.copy()
    # Missing securities detail = nothing reported in that category (ASSUMPTION, see docs/DATA_SOURCES.md).
    for c in ["SCAA", "SCAF", "SCHA", "SCHF"]:
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0)
    q = d["REPDTE"].dt.quarter  # YTD income fields -> annualize
    cre = d[["LNRECONS", "LNRENRES", "LNREMULT"]].apply(pd.to_numeric, errors="coerce").sum(axis=1, min_count=1)
    htm_loss = (d["SCHA"] - d["SCHF"]).clip(lower=0)
    afs_loss = (d["SCAA"] - d["SCAF"]).clip(lower=0)

    f = pd.DataFrame(index=d.index)
    f["log_assets"] = np.log(pd.to_numeric(d["ASSET"], errors="coerce").where(lambda s: s > 0))
    f["equity_ratio"] = _div(d["EQ"], d["ASSET"])
    f["leverage_ratio"] = pd.to_numeric(d["RBC1AAJ"], errors="coerce") / 100
    f["npl_ratio"] = _div(d["NCLNLS"], d["LNLSGR"])
    # "Texas ratio" (approx.: no other-real-estate-owned term): bad loans vs the cushion to absorb them.
    f["texas_ratio"] = _to_capital(d["NCLNLS"], d["EQ"].astype(float) + d["LNATRES"].astype(float), 50)
    f["reserve_coverage"] = _div(d["LNATRES"], d["NCLNLS"]).clip(upper=10)
    f["past_due_30_89"] = pd.to_numeric(d["P3ASSET"], errors="coerce") / 100
    f["nonaccrual_assets"] = pd.to_numeric(d["NAASSET"], errors="coerce") / 100
    f["nco_rate"] = pd.to_numeric(d["NTLNLSR"], errors="coerce") / 100
    f["roa"] = pd.to_numeric(d["ROA"], errors="coerce") / 100
    f["nim"] = pd.to_numeric(d["NIMY"], errors="coerce") / 100
    f["cost_of_funds"] = _div(d["EINTEXP"] * 4 / q, d["ASSET"])
    f["construction_share"] = _div(d["LNRECONS"], d["LNLSGR"])
    f["cre_share"] = _div(cre, d["LNLSGR"])
    f["cre_to_capital"] = _to_capital(cre, d["EQ"].astype(float) + d["LNATRES"].astype(float), 50)
    f["loans_to_assets"] = _div(d["LNLSNET"], d["ASSET"])
    g = d.groupby("CERT", sort=False)
    # growth uses the same bank's report exactly 4 / 12 quarters earlier (gaps -> NaN, not a wrong lag)
    for name, col, k in [("loan_growth_1y", "LNLSGR", 4), ("asset_growth_3y", "ASSET", 12)]:
        prev = g[col].shift(k)
        prev_date = g["REPDTE"].shift(k)
        ok = (d["REPDTE"] - prev_date).dt.days.between(k * 91 - 10, k * 91 + 10)
        f[name] = _div(d[col], prev.where(ok)).sub(1).clip(-1, 10)
    f["brokered_share"] = _div(d["BRO"], d["DEP"])
    f["noncore_share"] = _div(d["VOLIAB"], d["ASSET"])
    f["fhlb_share"] = _div(d["OTHBFHLB"], d["ASSET"])
    # --- rate / liquidity module ---
    f["liquid_assets"] = _div(d["CHBAL"].astype(float) + d["SCAF"] + d["SCHF"], d["ASSET"])
    # DEPUNINS covers domestic offices only; foreign-office deposits are not FDIC-insured either (docs/GROUNDING.md)
    foreign = pd.to_numeric(d["DEPFOR"], errors="coerce").fillna(0) if "DEPFOR" in d else 0.0
    uninsured = pd.to_numeric(d["DEPUNINS"], errors="coerce") + foreign
    f["uninsured_share"] = _div(uninsured, d["DEP"]).clip(upper=1)
    f["securities_share"] = _div(d["SC"], d["ASSET"])
    f["unrealized_loss_assets"] = _div(htm_loss + afs_loss, d["ASSET"])
    f["unrealized_loss_equity"] = _to_capital(htm_loss + afs_loss, d["EQ"], 50)
    # GAAP equity already carries AFS losses (via AOCI); HTM losses are hidden at amortized cost.
    f["htm_adjusted_equity"] = _div(d["EQ"].astype(float) - htm_loss, d["ASSET"])
    # Could cash + securities at market value cover the uninsured deposits if they all left?
    f["uninsured_coverage"] = _div(d["CHBAL"].astype(float) + d["SCAF"] + d["SCHF"], uninsured).clip(upper=20)
    return pd.concat([d[["CERT", "REPDTE", "STALP", "ASSET"]], f], axis=1)


def failures_table(raw: Path = RAW) -> pd.DataFrame:
    f = pd.read_parquet(raw / "failures.parquet")
    f = f[(f["RESTYPE"] == FAILURE_RESTYPE) & (f["FAILDATE"] <= pd.Timestamp(LAST_OUTCOME_DATE))]
    # a CERT can appear once per failure; keep the first (earliest) failure date
    return f.sort_values("FAILDATE").drop_duplicates("CERT")[["CERT", "NAME", "CITYST", "FAILDATE", "QBFASSET", "COST"]]


def add_labels(panel: pd.DataFrame, failures: pd.DataFrame,
               lag_days: int = REPORT_LAG_DAYS, horizon_days: int = HORIZON_DAYS,
               last_outcome=LAST_OUTCOME_DATE) -> pd.DataFrame:
    p = panel.merge(failures[["CERT", "FAILDATE"]], on="CERT", how="left")
    p["available"] = p["REPDTE"] + pd.Timedelta(days=lag_days)
    p["window_end"] = p["available"] + pd.Timedelta(days=horizon_days)
    too_late = p["FAILDATE"].notna() & (p["FAILDATE"] <= p["available"])
    unresolved = p["window_end"] > pd.Timestamp(last_outcome)
    p["y"] = (p["FAILDATE"].notna() & (p["FAILDATE"] > p["available"]) & (p["FAILDATE"] <= p["window_end"])).astype(int)
    p["days_to_failure"] = (p["FAILDATE"] - p["available"]).dt.days
    p["labeled"] = ~unresolved
    return p[~too_late].reset_index(drop=True)


def build(raw: Path = RAW) -> pd.DataFrame:
    fin = load_financials(raw)
    panel = add_labels(add_features(fin), failures_table(raw))
    out = PROCESSED / "panel.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(out, index=False)
    return panel


if __name__ == "__main__":
    p = build()
    lab = p[p["labeled"]]
    print(f"panel rows {len(p):,}  labeled {len(lab):,}  positives {lab['y'].sum():,} "
          f"({lab['y'].mean():.3%})  banks {p['CERT'].nunique():,}  "
          f"quarters {p['REPDTE'].min():%Y-%m}..{p['REPDTE'].max():%Y-%m}")
    print(lab.groupby(lab["REPDTE"].dt.year)["y"].sum().to_string())
