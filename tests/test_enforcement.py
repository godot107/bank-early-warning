"""Enforcement-action features: as-of correctness and the publication rule (docs/ENFORCEMENT_SCOPE.md)."""
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from enforcement import add_features  # noqa: E402
from sources import REPORTS  # noqa: E402


def _actions(rows):
    a = pd.DataFrame(rows, columns=["CERT", "level", "public", "term_public"])
    a["public"], a["term_public"] = pd.to_datetime(a["public"]), pd.to_datetime(a["term_public"])
    return a


def _panel(dates, cert=1):
    return pd.DataFrame({"CERT": cert, "available": pd.to_datetime(dates)})


def test_action_is_never_used_before_its_public_date():
    p = add_features(_panel(["2010-01-01", "2010-03-01", "2010-03-02"]), _actions([(1, 2, "2010-03-01", None)]))
    assert p["under_order"].tolist() == [0.0, 1.0, 1.0]
    assert p["order_level"].tolist() == [0.0, 2.0, 2.0]


def test_termination_ends_the_order_and_sets_resolved():
    p = add_features(_panel(["2011-01-01", "2012-06-01", "2015-01-01"]), _actions([(1, 1, "2010-01-01", "2012-01-01")]))
    assert p["under_order"].tolist() == [1.0, 0.0, 0.0]
    assert p["resolved_2y"].tolist() == [0.0, 1.0, 0.0]          # resolved within 2 years, then it ages out


def test_escalation_needs_an_older_weaker_order():
    a = _actions([(1, 1, "2008-01-01", None), (1, 3, "2010-06-01", None)])
    p = add_features(_panel(["2010-01-01", "2010-07-01"]), a)
    assert p["escalated_2y"].tolist() == [0.0, 1.0]
    assert p["order_level"].tolist() == [1.0, 3.0]


def test_other_banks_actions_do_not_leak():
    p = add_features(_panel(["2010-07-01"], cert=2), _actions([(1, 3, "2010-01-01", None)]))
    assert p["under_order"].iloc[0] == 0.0


@pytest.mark.skipif(not (REPORTS / "enforcement.json").exists(), reason="enforcement study not run")
def test_published_results_name_failed_banks_only():
    r = json.loads((REPORTS / "enforcement.json").read_text())
    text = json.dumps(r)
    assert "CERT" not in text and not re.search(r"(?-i:Bank [A-Z0-9]{7}\b)", text)
    assert all(b["failed"] for b in r["forward"]["failed_banks"])
    assert r["join"]["occ_matched"] / r["join"]["occ_actions"] > 0.7      # join rates are reported, not silently low
