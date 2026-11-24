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
    assert by_id["pca_not_well"]["threshold"] == 0.05


def test_breached_flags():
    frame = pd.DataFrame({f["metric"]: [0.0] for f in FLAGS})
    frame["leverage_ratio"] = 0.015
    ids = set(breached(frame)["flag_id"])
    assert {"pca_critical", "pca_under", "pca_not_well"} <= ids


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
