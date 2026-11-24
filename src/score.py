"""Dashboard data: one row per bank-quarter 2005Q1-2022Q4 with a risk score, tier, reasons and what-if inputs.

    python src/score.py      # -> data/processed/{bank_quarter,flags,kpi_catalog,drivers}.parquet + reports/score_backtest.json

Risk score (0-100) = the worse of two percentiles within the quarter:
    credit   walk-forward logistic regression on all ratios (trained only on outcomes known at the time)
    rate_run unrealized securities losses / equity x uninsured share (the 2023 mechanism; hindsight caveat)
Reasons = the model's top 3 drivers for that bank (coefficient x standardized value) + red-flag indicators
(src/kpis.py). Names: banks that failed are named; every other bank gets a stable pseudonym ("Bank 7KQ2M3X")
from a secret key in private/ — no certificate numbers for non-failed banks leave this script (docs/SCOPE.md).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kpis import FLAGS, TIER_ACTIONS, breached, catalog, tier  # noqa: E402
from panel import ALL_FEATURES, failures_table, load_financials  # noqa: E402
from sources import PROCESSED, REPORTS, ROOT  # noqa: E402
from split import time_split  # noqa: E402
from train import logit  # noqa: E402

FIRST, LAST = "2005-03-31", "2022-12-31"
KEY_FILE = ROOT / "private" / "pseudonym.key"
FLAG_MIN_SCORE = 80          # store indicator rows for Elevated+ banks (and every bank that later failed)

LABELS = {
    "log_assets": "Size", "equity_ratio": "Low equity", "leverage_ratio": "Low regulatory capital",
    "npl_ratio": "Bad loans (noncurrent)", "texas_ratio": "Bad loans vs capital", "reserve_coverage": "Thin reserves",
    "past_due_30_89": "Early delinquencies", "nonaccrual_assets": "Nonaccrual loans", "nco_rate": "Charge-offs",
    "roa": "Losses (ROA)", "nim": "Net interest margin", "cost_of_funds": "Costly funding",
    "construction_share": "Construction lending", "cre_share": "Commercial real estate share",
    "cre_to_capital": "CRE vs capital", "loans_to_assets": "Loan-heavy balance sheet",
    "loan_growth_1y": "Fast loan growth", "asset_growth_3y": "Fast 3-year growth", "brokered_share": "Brokered deposits",
    "noncore_share": "Noncore funding", "fhlb_share": "FHLB borrowing", "liquid_assets": "Low liquid assets",
    "uninsured_share": "Uninsured deposits", "securities_share": "Securities-heavy",
    "unrealized_loss_assets": "Unrealized losses vs assets", "unrealized_loss_equity": "Unrealized losses vs equity",
    "htm_adjusted_equity": "Equity after HTM losses", "uninsured_coverage": "Liquidity vs uninsured",
}
# For these, LOW values mean risk: a positive contribution with a low value reads "Low ...".


def pseudonym(cert: int, key: bytes) -> str:
    d = hmac.new(key, str(int(cert)).encode(), hashlib.sha256).digest()
    return "Bank " + base64.b32encode(d)[:7].decode()


def _key() -> bytes:
    KEY_FILE.parent.mkdir(exist_ok=True)
    if not KEY_FILE.exists():
        KEY_FILE.write_text(secrets.token_hex(32))
    return bytes.fromhex(KEY_FILE.read_text().strip())


def sig3(x: pd.Series) -> pd.Series:
    """Round money to 3 significant figures (less re-identifying precision for anonymized banks)."""
    x = x.astype(float)
    mag = np.floor(np.log10(x.abs().where(x != 0)))
    f = 10 ** (mag - 2)
    return (np.round(x / f) * f).fillna(x)


def walk_forward_scores(panel: pd.DataFrame) -> pd.DataFrame:
    out = []
    for year in range(int(FIRST[:4]), int(LAST[:4]) + 1):
        test = panel[(panel["REPDTE"] >= f"{year}-01-01") & (panel["REPDTE"] <= f"{year}-12-31")]
        lab_test = test[test["labeled"]]
        cutoff = (lab_test if len(lab_test) else test)["available"].min()
        lab = panel[panel["labeled"]]
        train = lab[lab["window_end"] <= cutoff]
        feats, m = logit(ALL_FEATURES)
        m.fit(train[feats], train["y"])
        p = m.predict_proba(test[feats])[:, 1]
        z = m[:-1].transform(test[feats])[:, :len(feats)]          # imputed + scaled, indicator columns dropped
        contrib = z * m[-1].coef_[0][:len(feats)]
        top = np.argsort(-contrib, axis=1)[:, :3]
        names = np.array([LABELS[f] for f in feats])
        d = pd.DataFrame({"credit_prob": p}, index=test.index)
        for i in range(3):
            pos = contrib[np.arange(len(test)), top[:, i]] > 0
            d[f"driver_{i + 1}"] = np.where(pos, names[top[:, i]], None)
        out.append(d)
        print(year, f"train {len(train):,} ({int(train['y'].sum())} failures)", flush=True)
    return pd.concat(out)


def build() -> dict:
    panel = pd.read_parquet(PROCESSED / "panel.parquet")
    panel = panel[(panel["REPDTE"] >= FIRST) & (panel["REPDTE"] <= LAST)].copy()
    full = pd.read_parquet(PROCESSED / "panel.parquet")   # labels/training rows need the pre-2005 history too
    sc = walk_forward_scores(full[full["REPDTE"] <= LAST])
    panel = panel.join(sc, how="left")

    fin = load_financials()
    raw_cols = ["EQ", "RBC1AAJ", "LNLSGR", "LNATRES", "NCLNLS", "LNRECONS", "LNRENRES", "LNREMULT", "DEP",
                "DEPUNINS", "CHBAL", "SCAA", "SCAF", "SCHA", "SCHF"]
    panel = panel.merge(fin[["CERT", "REPDTE", *raw_cols]], on=["CERT", "REPDTE"], how="left")
    for c in ["SCAA", "SCAF", "SCHA", "SCHF"]:
        panel[c] = pd.to_numeric(panel[c], errors="coerce").fillna(0.0)
    num = lambda c: pd.to_numeric(panel[c], errors="coerce").astype(float)  # noqa: E731
    capital = num("EQ") + num("LNATRES")
    cre = num("LNRECONS") + num("LNRENRES") + num("LNREMULT")
    panel["construction_to_capital"] = (num("LNRECONS") / capital.where(capital > 0)).where(capital > 0, 50.0)
    cre_prev = panel.assign(cre=cre).groupby("CERT")["cre"].shift(12)
    prev_ok = (panel["REPDTE"] - panel.groupby("CERT")["REPDTE"].shift(12)).dt.days.between(1082, 1102)
    cre_growth = cre / cre_prev.where(prev_ok & (cre_prev > 0)) - 1
    # hidden HTM losses are what push market-value equity to <= 2% (not just low equity to begin with)
    panel["htm_pushes_below_2pct"] = ((panel["htm_adjusted_equity"] <= 0.02) & (panel["equity_ratio"] > 0.02)).astype(float)
    panel["cre_conc_flag"] = ((panel["cre_to_capital"] >= 3) & (cre_growth >= 0.5)).astype(float)

    # scores
    q = panel["REPDTE"]
    rate = (panel["unrealized_loss_equity"].clip(lower=0) * panel["uninsured_share"]).fillna(0)
    panel["credit_pct"] = 100 * panel["credit_prob"].groupby(q).rank(pct=True)
    panel["rate_pct"] = 100 * rate.groupby(q).rank(pct=True, method="max")
    panel.loc[rate <= 0, "rate_pct"] = 0.0
    panel["risk_score"] = panel[["credit_pct", "rate_pct"]].max(axis=1).round(1)
    panel["lens"] = np.where(panel["rate_pct"] > panel["credit_pct"], "Rates & run", "Credit")
    panel["tier"] = panel["risk_score"].map(tier)
    panel["rank_in_quarter"] = (panel.sort_values(["risk_score", "credit_prob"], ascending=False)
                                .groupby("REPDTE").cumcount() + 1)

    # capital cushion (Tier 1 leverage x assets approximates Tier 1 capital; tangible equity ~ Tier 1)
    asset = num("ASSET")
    t1 = (num("RBC1AAJ") / 100 * asset).fillna(num("EQ"))
    panel["tier1_k"] = t1
    panel["loss_to_critical_k"] = ((t1 - 0.02 * asset) / 0.98).clip(lower=0)
    panel["loss_to_undercap_k"] = ((t1 - 0.04 * asset) / 0.96).clip(lower=0)

    # outcome + names (failed banks only)
    fails = failures_table()
    panel = panel.drop(columns=["FAILDATE"]).merge(fails[["CERT", "NAME", "CITYST", "FAILDATE"]], on="CERT", how="left")
    key = _key()
    failed = panel["FAILDATE"].notna()
    panel["bank"] = np.where(failed, panel["NAME"].str.title() + " (" + panel["CITYST"].fillna("") + ")",
                             panel["CERT"].map(lambda c: pseudonym(c, key)))
    panel["outcome"] = np.where(failed, "Failed " + panel["FAILDATE"].dt.strftime("%Y-%m-%d"), "Did not fail (through 2023)")
    panel["failed_within_1y"] = panel["y"].where(panel["labeled"])
    panel["bank_key"] = np.where(failed, "F" + panel["CERT"].astype(str), panel["bank"].str[5:])
    panel["bq"] = panel["bank_key"] + "_" + panel["REPDTE"].dt.strftime("%Y%m%d")
    panel["quarter"] = panel["REPDTE"].dt.year.astype(str) + " Q" + panel["REPDTE"].dt.quarter.astype(str)

    flags = breached(panel)
    flags["bq"] = panel.loc[flags["row"], "bq"].values
    keep = panel.loc[flags["row"], "risk_score"].values >= FLAG_MIN_SCORE
    keep |= failed.loc[flags["row"]].values
    flags = flags[keep].drop(columns="row")
    nflags = flags.groupby("bq").size()
    labels = {f["id"]: f["label"] for f in FLAGS}
    top_flag = (flags.sort_values("severity", ascending=False).groupby("bq")["flag_id"].first().map(labels))
    panel["red_flags"] = panel["bq"].map(nflags).fillna(0).astype(int)
    panel["top_red_flag"] = panel["bq"].map(top_flag)
    panel["tier_action"] = panel["tier"].map(TIER_ACTIONS)

    money = {"ASSET": "assets_m", "EQ": "equity_m", "tier1_k": "tier1_m", "DEP": "deposits_m",
             "DEPUNINS": "uninsured_m", "CHBAL": "cash_m", "SCAF": "afs_fv_m", "SCHF": "htm_fv_m", "SCHA": "htm_cost_m",
             "SCAA": "afs_cost_m", "LNLSGR": "loans_m", "NCLNLS": "noncurrent_m", "LNATRES": "reserves_m",
             "loss_to_critical_k": "loss_to_critical_m", "loss_to_undercap_k": "loss_to_undercap_m"}
    bq = panel[["bq", "bank_key", "bank", "quarter", "REPDTE", "STALP", "outcome", "failed_within_1y", "risk_score",
                "tier", "lens", "rank_in_quarter", "credit_pct", "rate_pct", "driver_1", "driver_2", "driver_3",
                "red_flags", "top_red_flag", "tier_action",
                "equity_ratio", "leverage_ratio", "npl_ratio", "texas_ratio", "roa", "cre_to_capital",
                "construction_to_capital", "brokered_share", "uninsured_share", "unrealized_loss_equity",
                "htm_adjusted_equity", "uninsured_coverage", "loan_growth_1y"]].copy()
    for src, dst in money.items():
        bq[dst] = sig3(pd.to_numeric(panel[src], errors="coerce").astype(float) / 1000)
    bq = bq.rename(columns={"REPDTE": "report_date", "STALP": "state"})
    # ~0.25% of reports have no GAAP equity figure: fall back to Tier 1 capital so the what-if math never treats
    # a missing value as zero capital (docs/DATA_SOURCES.md)
    bq["equity_m"] = bq["equity_m"].fillna(bq["tier1_m"])
    for c in ["credit_pct", "rate_pct"]:
        bq[c] = bq[c].round(1)
    ratio_cols = bq.select_dtypes("float").columns.difference(["risk_score", "credit_pct", "rate_pct", "failed_within_1y"])
    bq[ratio_cols] = bq[ratio_cols].replace([np.inf, -np.inf], np.nan).round(4)
    assert not bq.loc[~bq["outcome"].str.startswith("Failed"), "bank"].str.contains(r"\(").any()
    assert not bq["bq"].duplicated().any(), "pseudonym collision"

    PROCESSED.mkdir(exist_ok=True)
    bq.to_parquet(PROCESSED / "bank_quarter.parquet", index=False)
    flags.to_parquet(PROCESSED / "flags.parquet", index=False)
    catalog().to_parquet(PROCESSED / "kpi_catalog.parquet", index=False)
    return backtest(panel)


def backtest(panel: pd.DataFrame) -> dict:
    """How the dashboard score itself performs (walk-forward, labeled rows only)."""
    res = {}
    lab = panel[panel["labeled"]]
    for name, yrs in {"crisis_2008_2012": range(2008, 2013), "quiet_2013_2021": range(2013, 2022),
                      "2022_reports": [2022]}.items():
        g = lab[lab["REPDTE"].dt.year.isin(yrs)]
        r = {}
        for col in ["risk_score", "credit_pct", "rate_pct"]:
            top1 = g[col] >= 99
            top5 = g[col] >= 95
            r[col] = {"roc_auc": round(roc_auc_score(g["y"], g[col]), 3),
                      "pr_auc": round(average_precision_score(g["y"], g[col]), 3),
                      "recall_critical_top1pct": round(float(top1[g["y"] == 1].mean()), 3),
                      "recall_high_top5pct": round(float(top5[g["y"] == 1].mean()), 3),
                      "positives": int(g["y"].sum())}
        res[name] = r
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "score_backtest.json").write_text(json.dumps(res, indent=2))
    return res


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
    bq = pd.read_parquet(PROCESSED / "bank_quarter.parquet")
    print(f"bank_quarter {len(bq):,} rows; flags {len(pd.read_parquet(PROCESSED / 'flags.parquet')):,} rows")
    print(bq[bq["quarter"] == "2022 Q4"].nsmallest(8, "rank_in_quarter")[
        ["rank_in_quarter", "bank", "state", "assets_m", "risk_score", "lens", "driver_1", "top_red_flag", "outcome"]].to_string())
