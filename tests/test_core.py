import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from panel import add_features, add_labels  # noqa: E402
from sources import quarters  # noqa: E402
from split import time_split  # noqa: E402


def test_quarters_scope():
    q = quarters()
    assert q[0] == date(2001, 3, 31) and q[-1] == date(2023, 12, 31) and len(q) == 92


def _panel(dates, cert=1):
    return pd.DataFrame({"CERT": cert, "REPDTE": pd.to_datetime(dates)})


def test_labels_window_and_too_late():
    p = _panel(["2008-03-31", "2008-06-30", "2008-09-30", "2008-12-31"])
    fails = pd.DataFrame({"CERT": [1], "FAILDATE": pd.to_datetime(["2009-01-30"])})
    out = add_labels(p, fails, lag_days=45, horizon_days=365, last_outcome=date(2023, 12, 31))
    # 2008-12-31 report is public 2009-02-14, after the failure -> dropped (too late to warn)
    assert out["REPDTE"].max() == pd.Timestamp("2008-09-30")
    # 2008-03-31 public 2008-05-15, window to 2009-05-15 -> includes the failure
    assert out["y"].tolist() == [1, 1, 1]


def test_labels_outside_horizon_are_zero_and_unresolved_flagged():
    p = _panel(["2005-03-31", "2023-03-31"])
    fails = pd.DataFrame({"CERT": [1], "FAILDATE": pd.to_datetime(["2023-10-01"])})
    out = add_labels(p, fails, lag_days=45, horizon_days=365, last_outcome=date(2023, 12, 31))
    assert out.loc[0, "y"] == 0 and out.loc[0, "labeled"]
    assert not out.loc[1, "labeled"]   # window runs into 2024: outside the study scope


def test_time_split_has_no_future_outcomes():
    p = pd.concat([_panel(quarters(date(2003, 3, 31), date(2010, 12, 31)), cert=c) for c in (1, 2)])
    fails = pd.DataFrame({"CERT": [2], "FAILDATE": pd.to_datetime(["2009-06-01"])})
    lab = add_labels(p, fails, lag_days=45, horizon_days=365, last_outcome=date(2023, 12, 31))
    tr, te = time_split(lab, "2008-01-01", "2008-12-31")
    assert tr["window_end"].max() <= te["available"].min()
    assert tr["y"].sum() == 0          # the 2009 failure is not visible when predicting 2008
    assert te["y"].sum() > 0


def _fin(**over):
    base = dict(CERT=1, REPDTE=pd.Timestamp("2022-12-31"), STALP="CA", ASSET=1000, EQ=80, RBC1AAJ=8.0,
                IDT1RWAJR=12.0, LNLSGR=500, LNLSNET=495, NCLNLS=10, P3ASSET=0.5, NAASSET=0.3, LNATRES=5,
                NTLNLSR=0.2, ROA=1.0, NIMY=3.0, EINTEXP=20, INTINC=40, LNRECONS=20, LNRENRES=100, LNREMULT=30,
                LNRERES=200, LNCI=100, LNCON=50, DEP=900, DEPUNINS=600, BRO=10, VOLIAB=50, COREDEP=800,
                OTHBFHLB=0, CHBAL=20, SC=400, SCAA=100, SCAF=90, SCHA=300, SCHF=250)
    base.update(over)
    return pd.DataFrame([base])


def test_htm_losses_hidden_from_gaap_equity():
    f = add_features(_fin())
    assert f.loc[0, "unrealized_loss_assets"] == pytest.approx(60 / 1000)
    # AFS loss (10) is already inside EQ; only the HTM loss (50) is subtracted
    assert f.loc[0, "htm_adjusted_equity"] == pytest.approx(30 / 1000)
    assert f.loc[0, "uninsured_share"] == pytest.approx(600 / 900)
    assert f.loc[0, "cost_of_funds"] == pytest.approx(20 * 4 / 4 / 1000)  # Q4 YTD = full year


def test_foreign_deposits_count_as_uninsured():
    f = add_features(_fin(DEPFOR=90))
    assert f.loc[0, "uninsured_share"] == pytest.approx((600 + 90) / 900)


def test_growth_needs_the_exact_prior_quarter():
    rows = pd.concat([_fin(REPDTE=pd.Timestamp(d), LNLSGR=v) for d, v in
                      [("2020-12-31", 100), ("2021-03-31", 100), ("2021-06-30", 100), ("2021-09-30", 100),
                       ("2021-12-31", 150), ("2022-12-31", 300)]], ignore_index=True)
    f = add_features(rows)
    assert f.loc[4, "loan_growth_1y"] == pytest.approx(0.5)
    # 2022-12-31 is 4 rows after 2021-03-31 only because quarters are missing -> must be NaN, not 200%
    assert pd.isna(f.loc[5, "loan_growth_1y"])


def test_negative_equity_is_riskiest_not_safest():
    f = add_features(_fin(EQ=-20))
    assert f.loc[0, "unrealized_loss_equity"] == 50
    assert f.loc[0, "texas_ratio"] == 50
