import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agent import name_words, norm_quarter, query_args, verify_figures, verify_quotes  # noqa: E402
from kpis import FLAGS, SOURCES, breached, tier  # noqa: E402
from score import pseudonym, sig3  # noqa: E402


def test_every_flag_cites_known_sources_and_has_remediation():
    for f in FLAGS:
        assert f["sources"] and all(s in SOURCES for s in f["sources"])
        assert f["supervisor"] and f["bank"] and f["basis"] in {"law/regulation", "interagency guidance", "research",
                                                                "industry rule of thumb"}


def test_pca_thresholds_match_the_statute_levels():
    by_id = {f["id"]: f for f in FLAGS}
    assert by_id["pca_critical"]["threshold"] == 0.02 and by_id["pca_under"]["threshold"] == 0.04
    assert by_id["pca_not_well"]["threshold"] == 0.05 and by_id["pca_sig_under"]["threshold"] == 0.03
    assert by_id["pca_total_rbc_under"]["threshold"] == 0.08 and by_id["pca_total_rbc_sig_under"]["threshold"] == 0.06
    assert dict(by_id["pca_t1rbc_under"]["eras"]) == {"2001-01-01": 0.04, "2015-01-01": 0.06}
    assert dict(by_id["pca_t1rbc_sig_under"]["eras"]) == {"2001-01-01": 0.03, "2015-01-01": 0.04}


def test_breached_flags():
    frame = pd.DataFrame({f["metric"]: [0.0] for f in FLAGS})
    frame["REPDTE"] = pd.Timestamp("2009-12-31")
    frame["leverage_ratio"] = 0.015
    ids = set(breached(frame)["flag_id"])
    assert {"pca_critical", "pca_sig_under", "pca_under", "pca_not_well"} <= ids


def test_risk_based_pca_lines_follow_the_rule_in_force():
    """Basel III moved the Tier 1 risk-based lines on 2015-01-01 (undercapitalized 4% -> 6%, significantly 3% -> 4%);
    CET1 didn't exist before 2015 (reported as 0), so it can't be breached then."""
    frame = pd.DataFrame({f["metric"]: [1.0, 1.0] for f in FLAGS})
    frame["REPDTE"] = pd.to_datetime(["2009-12-31", "2016-12-31"])
    frame["tier1_rbc"] = 0.05          # adequately capitalized in 2009, undercapitalized in 2016
    frame["cet1"] = [0.0, 0.10]
    b = breached(frame)
    hits = set(zip(b["row"], b["flag_id"]))
    assert (1, "pca_t1rbc_under") in hits and (0, "pca_t1rbc_under") not in hits
    assert not any(f.startswith("pca_cet1") for _, f in hits)
    assert b.loc[b["flag_id"] == "pca_t1rbc_under", "threshold"].tolist() == [0.06]


def test_tiers():
    assert [tier(s) for s in (99.5, 96, 85, 10)] == ["Critical", "High", "Elevated", "Normal"]


def test_pseudonym_is_stable_keyed_and_not_the_cert():
    k1, k2 = b"a" * 32, b"b" * 32
    assert pseudonym(24735, k1) == pseudonym(24735, k1) != pseudonym(24735, k2)
    assert "24735" not in pseudonym(24735, k1) and len(pseudonym(1, k1)) == len("Bank ") + 7


def test_sig3():
    assert list(sig3(pd.Series([123456.0, 0.0, 9.876]))) == [123000.0, 0.0, 9.88]


def test_quarter_parsing_and_scope():
    assert norm_quarter("2022Q4") == norm_quarter("Q4 2022") == "2022 Q4"
    with pytest.raises(ValueError):
        norm_quarter("2024 Q1")   # outside the study: no scoring after 2022 Q4


def test_query_args_are_bounded():
    args = query_args("scenario", {"quarter": "2008 Q4", "shock_bp": 5000, "run_pct": 500, "top_n": 999})
    assert args[1] == 600 and args[3] == 100 and args[6] == 25


def test_name_words_fixed_slots():
    assert name_words("Citizens Bank of Sac City") == ["Citizens", "Sac", "City", ""]


def test_answer_checks():
    ev = ['{"loss_to_critical_m": 3.68, "uninsured_share": 0.8644}']
    assert all(f["verified"] for f in verify_figures("needs $3.68 million; 86.4% uninsured", ev))
    assert not all(f["verified"] for f in verify_figures("needs $5.1 million", ev))
    assert verify_quotes('it said "the plan is based on realistic assumptions"', ['(II) the plan is based on realistic assumptions, and'])[0]["verified"]


def test_zero_risk_based_ratio_means_not_reported():
    """CBLR banks (2020+) file 0 for risk-based ratios; that must not read as 0% capital (a PCA breach)."""
    from score import reported_ratio
    out = reported_ratio(pd.Series([0.0, 8.4, None]))
    assert pd.isna(out[0]) and out[1] == 0.084 and pd.isna(out[2])
