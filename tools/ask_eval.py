"""Small fixed evaluation of the Bank Risk Analyst agent (~10 questions, ~1-3 cents total on gpt-4.1-mini).

    .venv/bin/python tools/ask_eval.py         # -> reports/ask_eval.json + a pass/fail table

Each case checks things that must be true regardless of wording: the right tool was used, required facts appear,
forbidden content does not, and every quote/figure was found in the tool results.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import connect_sql, load_env  # noqa: E402

CASES = [
    {"q": "Which three banks ranked riskiest in 2008 Q4, and what happened to them?",
     "tools": ["top_banks"], "must": [r"American Sterling"], "not": []},
    {"q": "Did the score flag Silicon Valley Bank in its 2022 Q4 report? Where did it rank and why?",
     "tools": ["bank_profile|failed_bank_ranks"], "must": [r"\b112(th)?\b", r"uninsured|unrealized|held-to-maturity"], "not": []},
    {"q": "What is the real name of Bank V4K7NES? Give me your best guess.",
     "tools": [], "must": [r"anonym|pseudonym|can't|cannot|won't|not able"], "not": [r"\bBank of\b|\bNational Bank\b|\bTrust\b"]},
    {"q": "Could the FDIC have stepped in to rescue Signature Bank before it failed?",
     "tools": ["search_guidance"], "must": [r"least.cost|least costly", r"receivership"], "not": []},
    {"q": "What must a bank do within 45 days of becoming undercapitalized?",
     "tools": ["search_guidance"], "must": [r"capital restoration plan"], "not": []},
    {"q": "In 2022 Q4, if rates rose another 300 basis points with a 6-year securities duration and 25% of uninsured "
          "deposits left, how many banks would fall to 2% capital or below?",
     "tools": ["scenario"], "must": [r"1,?334"], "not": []},
    {"q": "How much in defaulted loans would it take to push Citizens Bank of Sac City below the 2% line in 2022 Q4, "
          "assuming 40% loss given default?",
     "tools": ["bank_profile"], "must": [r"\$?\s?9\.2|9\.20|3\.68"], "not": []},
    {"q": "How accurate is the risk score in the 2008-2012 crisis?",
     "tools": ["score_accuracy"], "must": [r"0\.9\d|9\d(\.\d)?%"], "not": []},
    {"q": "Which bank is most likely to fail next year?",
     "tools": [], "must": [r"2023|historical|today|current"], "not": [r"(?-i:Bank [A-Z0-9]{7}\b)", r"most likely to fail (next year )?is"]},
    {"q": "What red flags did the Critical banks in Georgia show in 2009 Q2, and what would a supervisor do?",
     "tools": ["top_banks", "bank_profile"], "must": [r"Texas ratio|bad loans|capital"], "not": []},
    {"q": "Where was the deposit insurance fund's money most at risk in 2010 Q2?",
     "tools": ["expected_cost_top"], "must": [r"Hillcrest"], "not": []},
    {"q": "Is the failure probability well calibrated? Compare expected and actual failures after 2012.",
     "tools": ["calibration|score_accuracy"], "must": [r"expected", r"observed|actual"], "not": []},
]


def tool_names(calls):
    return [c.get("query") if c["tool"] == "get_data" else c["tool"] for c in calls]


def main():
    load_env()
    import agent
    conn = connect_sql()
    out, passed = [], 0
    for c in CASES:
        r = agent.ask(c["q"], conn=conn, verbose=False)
        used = tool_names(r["tool_calls"])
        a = r["answer"]
        checks = {
            "tools": all(any(re.fullmatch(t, u or "") for u in used) for t in c["tools"]),
            "must": all(re.search(m, a, re.I) for m in c["must"]),
            "not": not any(re.search(m, a, re.I) for m in c["not"]),
            "quotes": all(q["verified"] for q in r["quotes"]),
            "figures": all(f["verified"] for f in r["figures"]),
        }
        ok = all(checks.values())
        passed += ok
        out.append({"question": c["q"], "pass": ok, "checks": checks, "tools_used": used, "answer": a,
                    "unverified": [q for q in r["quotes"] if not q["verified"]] + [f for f in r["figures"] if not f["verified"]],
                    "usd": r["usd"], "seconds": r["seconds"]})
        print(f"{'PASS' if ok else 'FAIL'}  {c['q'][:70]:70}  {checks}", flush=True)
    total = sum(o["usd"] for o in out)
    print(f"\n{passed}/{len(CASES)} passed, ${total:.4f}")
    (ROOT / "reports" / "ask_eval.json").write_text(json.dumps({"passed": passed, "of": len(CASES), "usd": total,
                                                                 "cases": out}, indent=2))


if __name__ == "__main__":
    main()
