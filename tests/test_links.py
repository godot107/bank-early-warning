"""Links in chat answers and Power BI: built from stored keys only, verified against tool results (docs/SECURITY.md)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agent import capital_to_reach, verify_links  # noqa: E402
from common import detail_url, fdic_url, page_id  # noqa: E402

R = "https://app.powerbi.com/groups/g/reports/r"


def test_detail_url_filters_bank_and_quarter():
    u = detail_url(R, "F57488", "2008 Q4")
    assert u.startswith(f"{R}/{page_id('bank_detail')}?filter=")
    assert "bank_quarter/bank_key%20eq%20'F57488'" in u and "detail_quarter/quarter%20eq%20'2008%20Q4'" in u


def test_detail_url_rejects_anything_but_a_key():
    assert detail_url(R, "X' or 1 eq 1 or 'a") is None
    assert detail_url(R, "f57488") is None and detail_url("", "F1") is None
    assert "detail_quarter" not in detail_url(R, "ABC1234", "2008 Q4' or 'x")


def test_fdic_link_only_for_failed_banks():
    assert fdic_url("F57488").endswith("/details/57488")
    assert fdic_url("VUIMJC6") is None and fdic_url("F") is None


def test_page_id_matches_report_generator():
    import powerbi
    assert powerbi.vid("page", "bank_detail") == page_id("bank_detail")


def test_links_must_come_from_tool_results():
    ev = ['{"rows": [{"bank": "Corus Bank", "detail_url": "' + detail_url(R, "F1", "2008 Q4") + '"}]}']
    ans = f"See [Corus]({detail_url(R, 'F1', '2008 Q4')}) and [this](https://evil.example/x) or [edited]({detail_url(R, 'F2', '2008 Q4')})."
    got = {x["url"]: x["verified"] for x in verify_links(ans, ev)}
    assert got[detail_url(R, "F1", "2008 Q4")] is True
    assert got["https://evil.example/x"] is False and got[detail_url(R, "F2", "2008 Q4")] is False


def test_capital_to_reach_counts_new_capital_on_the_balance_sheet():
    # Tier 1 30 on assets 1,000 (3%): (30 + C) / (1000 + C) = 5% -> C = 21.05
    assert capital_to_reach(30, 1000, 0.05) == 21.05
    assert capital_to_reach(80, 1000, 0.05) == 0.0 and capital_to_reach(None, 1000, 0.05) is None


def test_capital_status_says_which_side_of_the_line():
    from agent import capital_status
    assert "ABOVE the 5%" in capital_status(0.072) and "BELOW the 4%" in capital_status(0.035)
    assert "critically" in capital_status(0.015) and "not reported" in capital_status(None)
