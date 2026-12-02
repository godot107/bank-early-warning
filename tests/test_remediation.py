"""Remediation playbook: option logic, the in-brief summary, and the publication rule (aggregates only)."""
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kpis import FLAGS  # noqa: E402
from remediation import MARKERS, OUTCOMES, SITUATIONS, _options, in_brief  # noqa: E402
from sources import REPORTS  # noqa: E402


def _row(**kw):
    base = dict(tier1_m=100, tier1_m_1=100, roa=-0.01, roa_1=-0.01, assets_m=1000, assets_m_1=1000,
                loans_con_m=200, loans_con_m_1=200, construction_to_capital=2.0, loans_cre_m=400, loans_cre_m_1=400,
                cre_to_capital=4.0, brokered_share=0.2, brokered_share_1=0.2, reserves_m=10, loans_m=500,
                reserves_m_1=10, loans_m_1=500)
    return {**base, **kw}


def test_options_measure_the_step_and_respect_eligibility():
    e = pd.DataFrame([_row(tier1_m_1=110, loans_con_m_1=140, brokered_share_1=0.1),
                      _row(roa=0.01, brokered_share=0.05, brokered_share_1=0.01)])
    o = _options(e)
    took, elig, _ = o["Raise capital (Tier 1 dollars up 5%+)"]
    assert took.tolist() == [True, False]
    took, elig, _ = o["Cut construction loans (dollars down 25%+)"]
    assert took.tolist() == [True, False] and elig.all()
    took, elig, _ = o["Replace brokered deposits (share down 25%+)"]
    assert elig.tolist() == [True, False]          # 5% brokered is below the flag, so not eligible
    took, elig, _ = o["Return to profit (ROA > 0 a year later)"]
    assert elig.tolist() == [True, False]          # already profitable: not eligible


def test_situations_use_real_catalog_flags():
    ids = {f["id"] for f in FLAGS}
    for s, flags in SITUATIONS.items():
        assert set(flags) <= ids, s


def test_in_brief_separates_markers_from_actions_and_spots_forced_steps():
    def opt(took, t_fail, n_fail):
        return {"took": took, "eligible": 100, "catalog_wording": "",
                "took_it": {"n": 50, OUTCOMES[0]: t_fail, OUTCOMES[1]: 0.2, OUTCOMES[2]: 0.3},
                "did_not": {"n": 50, OUTCOMES[0]: n_fail, OUTCOMES[1]: 0.2, OUTCOMES[2]: 0.3}}
    book = {"X": {"banks": 100, "outcomes": {OUTCOMES[0]: 0.5}, "options": {
        MARKERS[1]: opt(0.1, 0.1, 0.6),
        "Cut construction loans (dollars down 25%+)": opt(0.3, 0.4, 0.6),
        "Shrink the balance sheet (assets down 5%+)": opt(0.6, 0.7, 0.4)}}}
    b = in_brief(book)[0]
    assert b["marker"]["option"] == MARKERS[1]
    assert b["action"]["option"] == "Cut construction loans (dollars down 25%+)"
    assert b["taken_more_by_failed_banks"] == ["Shrink the balance sheet (assets down 5%+)"]


@pytest.mark.skipif(not (REPORTS / "remediation.json").exists(), reason="remediation study not run")
def test_published_results_are_aggregates_only():
    text = (REPORTS / "remediation.json").read_text() + (REPORTS / "REMEDIATION.md").read_text()
    assert not re.search(r"\bBank [A-Z0-9]{7}\b", text)          # no pseudonyms
    assert not re.search(r"\bF\d{3,6}\b", text)                   # no failed-bank keys / CERTs
    assert not re.search(r"\bCERT\b", text)
    r = json.loads((REPORTS / "remediation.json").read_text())
    assert r["entries"] >= r["with_follow_up"] > 1000
    for d in r["did_it_happen"].values():
        assert sum(d[g]["n"] for g in OUTCOMES) == d["All"]["n"]
