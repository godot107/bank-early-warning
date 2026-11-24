import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import severity  # noqa: E402
from panel import ALL_FEATURES  # noqa: E402


def _failed(n, year, rate, seed=0):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame(rng.normal(size=(n, len(ALL_FEATURES))), columns=ALL_FEATURES)
    d["loss_rate"] = rate
    d["FAILDATE"] = pd.Timestamp(f"{year}-06-01")
    return d


def test_predictions_stay_inside_observed_loss_range():
    train = pd.concat([_failed(40, 2009, 0.1, 1), _failed(40, 2010, 0.3, 2)], ignore_index=True)
    test = _failed(5, 2011, 0.0, 3)
    test["log_assets"] = 1e3                      # absurdly large bank: a linear model would extrapolate
    p = severity._fit_predict("ridge", train, test)
    lo, hi = train["loss_rate"].quantile([0.05, 0.95])
    assert (p >= lo - 1e-12).all() and (p <= hi + 1e-12).all()


def test_walk_forward_uses_only_earlier_failures(monkeypatch):
    early = _failed(40, 2006, 0.10, 1)
    late = _failed(40, 2009, 0.90, 2)          # must not influence predictions for 2007
    d = pd.concat([early, late], ignore_index=True)
    d["COST"], d["QBFASSET"] = 1.0, 100.0
    monkeypatch.setattr(severity, "last_reports", lambda panel: d)
    rows = _failed(10, 2007, 0.0, 3).assign(REPDTE=pd.Timestamp("2007-03-31"), ASSET=50.0)
    out = severity.walk_forward_loss_rate(None, rows, "ridge")
    assert np.allclose(out, 0.10)


def test_no_loss_estimate_beyond_the_largest_known_failure(monkeypatch):
    d = _failed(40, 2006, 0.10, 1)
    d["COST"], d["QBFASSET"] = 1.0, 100.0
    monkeypatch.setattr(severity, "last_reports", lambda panel: d)
    rows = _failed(2, 2007, 0.0, 3).assign(REPDTE=pd.Timestamp("2007-03-31"), ASSET=[50.0, 5000.0])
    out = severity.walk_forward_loss_rate(None, rows, "ridge")
    assert out.notna().iloc[0] and out.isna().iloc[1]
