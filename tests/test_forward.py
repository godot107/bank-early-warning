"""Forward test: scope constants and the publication rule (docs/FORWARD_TEST.md)."""
import json
import re
import sys
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sources import (FORWARD_FIRST_REPORT, FORWARD_LAST_REPORT, FORWARD_OUTCOME_ASOF, HORIZON_DAYS,  # noqa: E402
                     LAST_OUTCOME_DATE, REPORT_LAG_DAYS, REPORTS)


def test_every_forward_window_is_closed_and_first_public_after_the_study():
    assert FORWARD_FIRST_REPORT + timedelta(days=REPORT_LAG_DAYS) > LAST_OUTCOME_DATE
    assert FORWARD_LAST_REPORT + timedelta(days=REPORT_LAG_DAYS + HORIZON_DAYS) <= FORWARD_OUTCOME_ASOF


@pytest.mark.skipif(not (REPORTS / "forward.json").exists(), reason="forward test not run")
def test_published_results_hold_no_survivor_rows():
    r = json.loads((REPORTS / "forward.json").read_text())
    text = json.dumps(r)
    assert "CERT" not in text and not re.search(r"(?-i:Bank [A-Z0-9]{7}\b)", text)   # no pseudonyms either
    assert set(r) == {"setup", "auc", "tiers", "calibration", "failed_banks", "deviations"}
    assert all(b["failed"] for b in r["failed_banks"])          # only banks that failed are listed


@pytest.mark.skipif(not (REPORTS / "forward_post.json").exists(), reason="forward addendum not run")
def test_addendum_names_only_banks_that_closed_after_the_cutoff():
    r = json.loads((REPORTS / "forward_post.json").read_text())
    text = json.dumps(r)
    assert "CERT" not in text and not re.search(r"(?-i:Bank [A-Z0-9]{7}\b)", text)
    assert r["outcome_cutoff"] == str(FORWARD_OUTCOME_ASOF)
    assert all(b["failed"] > r["outcome_cutoff"] for b in r["banks"])
    assert all(x["public"] < b["failed"] for b in r["banks"] for x in b["reports"])   # only reports public before the closing
