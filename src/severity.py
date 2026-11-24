"""Loss severity: if a bank failed, what share of its assets would the FDIC's Deposit Insurance Fund lose?

    python src/severity.py      # evaluation -> reports/severity.json (time split + leave-one-year-out on the train era)

Target: FDIC's estimated loss to the DIF (failures data COST) / total assets at failure (QBFASSET), for every failure
2001-2023, as published (15 have COST = 0, e.g. Washington Mutual, bought whole with no loss to the fund; Signature
Bank also shows 0 in the data. All kept: the target is the FDIC's own published figure). Features: the failed bank's LAST usable Call Report before failing
(the same ratios as the failure model). Models fixed up front: median (baseline), ridge regression, gradient
boosting; the one used by the dashboard is chosen by leave-one-year-out CV on failures up to 2010 only, then
reported once on 2011-2023 failures.

Expected loss used by the dashboard = calibrated failure probability x assets x predicted loss rate (src/score.py).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from panel import ALL_FEATURES, failures_table  # noqa: E402
from sources import PROCESSED, REPORTS  # noqa: E402

SEED = 7
MIN_TRAIN = 30          # fewer known failures than this -> fall back to their median loss rate


def last_reports(panel: pd.DataFrame) -> pd.DataFrame:
    """One row per failed bank: its last report that was public before it failed, plus the FDIC loss rate."""
    f = failures_table()
    f = f[f["FAILDATE"].dt.year >= 2001]
    rows = panel[panel["FAILDATE"].notna()].sort_values("REPDTE").groupby("CERT").tail(1)
    d = rows.merge(f[["CERT", "NAME", "COST", "QBFASSET"]], on="CERT")
    d["loss_rate"] = (d["COST"] / d["QBFASSET"]).clip(0, 1)
    d["fail_year"] = d["FAILDATE"].dt.year
    return d


def models() -> dict:
    return {
        "ridge": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=10.0)),
        "hgb": HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=200, min_samples_leaf=20,
                                             l2_regularization=1.0, random_state=SEED),
    }


def _fit_predict(name: str, train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    if name == "median":
        return np.full(len(test), train["loss_rate"].median())
    m = models()[name]
    m.fit(train[ALL_FEATURES], train["loss_rate"])
    # no extrapolation on inputs either: clamp each ratio to the 1st-99th percentile seen among training failures
    lo_x, hi_x = train[ALL_FEATURES].quantile(0.01), train[ALL_FEATURES].quantile(0.99)
    test = test.assign(**{f: test[f].clip(lo_x[f], hi_x[f]) for f in ALL_FEATURES})
    # keep predictions inside the range of losses actually seen (a linear model extrapolates for banks far larger
    # than any training failure, e.g. SVB -> a negative loss rate)
    lo, hi = train["loss_rate"].quantile([0.05, 0.95])
    return np.clip(m.predict(test[ALL_FEATURES]), lo, hi)


def _scores(y, p, assets) -> dict:
    err = np.abs(y - p)
    return {"n": int(len(y)), "mae": round(float(err.mean()), 4),
            "asset_weighted_mae": round(float((err * assets).sum() / assets.sum()), 4),
            "corr": round(float(np.corrcoef(y, p)[0, 1]), 3) if np.std(p) > 0 else None,
            "dollar_error_total_bn": round(float(((p - y) * assets).sum() / 1e6), 2)}   # assets in $ thousands


def evaluate(d: pd.DataFrame) -> dict:
    zero = sorted(d.loc[d["COST"] <= 0, "NAME"].str.title())   # kept: the FDIC's published estimate is the target
    train, test = d[d["fail_year"] <= 2010], d[d["fail_year"] > 2010]
    names = ["median", "ridge", "hgb"]
    loyo = {}
    for name in names:   # leave-one-year-out inside the training era -> model choice
        preds = pd.Series(index=train.index, dtype=float)
        for y in sorted(train["fail_year"].unique()):
            tr, te = train[train["fail_year"] != y], train[train["fail_year"] == y]
            preds[te.index] = _fit_predict(name, tr, te)
        loyo[name] = _scores(train["loss_rate"].values, preds.values, train["QBFASSET"].values)
    chosen = min(names, key=lambda n: loyo[n]["mae"])
    held = {name: _scores(test["loss_rate"].values, _fit_predict(name, train, test), test["QBFASSET"].values)
            for name in names}
    # named examples (failed banks only)
    ex = test.assign(pred=_fit_predict(chosen, train, test))
    ex = ex[ex["fail_year"] == 2023]
    return {"train_failures_le_2010": len(train), "test_failures_2011_2023": len(test),
            "zero_cost_failures_kept": zero,
            "leave_one_year_out_train_era": loyo, "chosen": chosen, "held_out_2011_2023": held,
            "examples": [{"bank": r.NAME.title(), "actual": round(r.loss_rate, 3), "predicted": round(r.pred, 3)}
                         for r in ex.itertuples()]}


def walk_forward_loss_rate(panel: pd.DataFrame, rows: pd.DataFrame, name: str) -> pd.Series:
    """Predicted loss rate for every row, by year, from failures whose cost was known before that year."""
    d = last_reports(panel)
    out = pd.Series(index=rows.index, dtype=float)
    for year, g in rows.groupby(rows["REPDTE"].dt.year):
        known = d[d["FAILDATE"] < pd.Timestamp(f"{year}-01-01")]
        if len(known) < MIN_TRAIN:
            out[g.index] = known["loss_rate"].median() if len(known) else d["loss_rate"].median()
        else:
            out[g.index] = _fit_predict(name, known, g)
        # domain of applicability: no loss estimate for banks larger than any failure the model has seen
        max_known = known["QBFASSET"].max() if len(known) else 0
        out[g.index[g["ASSET"].astype(float) > max_known]] = np.nan
    return out


if __name__ == "__main__":
    panel = pd.read_parquet(PROCESSED / "panel.parquet")
    res = evaluate(last_reports(panel))
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "severity.json").write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=1))
