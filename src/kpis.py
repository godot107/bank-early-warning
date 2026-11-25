"""Single source of truth for the dashboard's red-flag indicators ("KPI reasons") and remediation steps.

Each indicator has:
    basis     "law/regulation" | "interagency guidance" | "research" | "industry rule of thumb" — how firm the
              threshold is. Only PCA capital levels are bright lines in law; everything else is a screen.
    camels    which CAMELS component it speaks to (Capital, Asset quality, Management, Earnings, Liquidity,
              Sensitivity to market risk) — the rating system supervisors use.
    supervisor / bank   typical remediation, written for a general reader. Supervisory steps escalate:
              off-site monitoring -> earlier exam -> informal action (board resolution, MOU) -> formal action
              (consent order / cease-and-desist) -> Prompt Corrective Action (PCA) mandatory steps ->
              receivership decision. The FDIC cannot simply bail out an open bank: since 1991 it must use the
              least costly resolution, and since 2010 the systemic-risk exception applies only in receivership.
Sources are listed in SOURCES and cited by key. Sources were checked on 2026-11-24 (docs/INDICATORS.md).
"""
from __future__ import annotations

import pandas as pd

SOURCES = {
    "pca_statute": ("Federal Deposit Insurance Act, Section 38: Prompt Corrective Action (12 U.S.C. 1831o)",
                    "https://www.fdic.gov/federal-deposit-insurance-act/section-38-prompt-corrective-action"),
    "pca_manual": ("FDIC Formal and Informal Enforcement Actions Manual, Ch. 5: Prompt Corrective Action",
                   "https://www.fdic.gov/system/files/2024-07/ch-05.pdf"),
    "cd_manual": ("FDIC Formal and Informal Enforcement Actions Manual, Ch. 4: Cease and Desist Actions",
                  "https://www.fdic.gov/bank-examinations/chapter-4-cease-and-desist-actions.pdf"),
    # CFR text from the official annual edition on govinfo (eCFR answers scripted requests with a bot-check page)
    "brokered": ("12 CFR 337.6: Brokered deposits (CFR 2024 edition)",
                 "https://www.govinfo.gov/content/pkg/CFR-2024-title12-vol5/pdf/CFR-2024-title12-vol5-sec337-6.pdf"),
    "rate_cap": ("12 CFR 337.7: Interest rate restrictions for less than well capitalized banks (CFR 2024 edition)",
                 "https://www.govinfo.gov/content/pkg/CFR-2024-title12-vol5/pdf/CFR-2024-title12-vol5-sec337-7.pdf"),
    "pca_levels": ("12 CFR 324.403: Capital measures and capital category definitions (PCA, from 2015; CFR 2024 edition)",
                   "https://www.govinfo.gov/content/pkg/CFR-2024-title12-vol5/pdf/CFR-2024-title12-vol5-sec324-403.pdf"),
    "pca_levels_2014": ("12 CFR 325.103: Capital measures and capital category definitions (PCA, before 2015; CFR 2014 edition)",
                        "https://www.govinfo.gov/content/pkg/CFR-2014-title12-vol5/pdf/CFR-2014-title12-vol5-sec325-103.pdf"),
    "closing_grounds": ("12 U.S.C. 1821: Insurance funds (incl. 1821(c)(5), grounds for appointing a conservator or receiver)",
                        "https://www.law.cornell.edu/uscode/text/12/1821"),
    "cre_2006": ("Interagency Guidance: Concentrations in Commercial Real Estate Lending (2006)",
                 "https://www.fdic.gov/regulations/laws/federal/2006/06notice1212.pdf"),
    "irr_faq": ("FDIC FIL-2-2012: Interest Rate Risk Management FAQ",
                "https://www.fdic.gov/news/financial-institution-letters/2012/fil12002.html"),
    "rms_7_1": ("FDIC RMS Manual of Examination Policies, Section 7.1: Sensitivity to Market Risk",
                "https://www.fdic.gov/risk-management-manual-examination-policies/section-7-1.pdf"),
    "jmps": ("Jiang, Matvos, Piskorski & Seru, Monetary Tightening and U.S. Bank Fragility in 2023 (NBER w31048, 2023)",
             "https://www.nber.org/papers/w31048"),
    "svb_mlr": ("Federal Reserve OIG, Material Loss Review of Silicon Valley Bank (2023), summary",
                "https://oig.federalreserve.gov/reports/board-material-loss-review-silicon-valley-bank-summary-sep2023.pdf"),
    "sbny_mlr": ("FDIC OIG, Material Loss Review of Signature Bank of New York (EVAL-24-02, 2023)",
                 "https://www.fdicoig.gov/sites/default/files/reports/2023-10/EVAL-24-02.pdf"),
    "sbny_fdic": ("FDIC's Supervision of Signature Bank (internal review, April 2023)",
                  "https://www.fdic.gov/news/press-releases/2023/pr23033a.pdf"),
    "cole_white": ("Cole & White, Deja Vu All Over Again (J. Financial Services Research, 2012)",
                   "https://doi.org/10.1007/S10693-011-0116-9"),
    "clv": ("Correia, Luck & Verner, Failing Banks (NBER w32907, 2024)", "https://www.nber.org/papers/w32907"),
    "scor": ("FDIC Banking Review (2003): The SCOR System of Off-Site Monitoring",
             "https://www.fdic.gov/analysis/archived-research/banking-review/br15n3full.pdf"),
    "sre_crs": ("Congressional Research Service IF12378: Bank Failures: The FDIC's Systemic Risk Exception",
                "https://www.congress.gov/crs_external_products/IF/PDF/IF12378/IF12378.2.pdf"),
    "resolutions": ("FDIC Resolutions Handbook", "https://www.fdic.gov/bank-failures/resolutions-handbook.pdf"),
    "crisis_ch4": ("FDIC, Crisis and Response (2008-2013), Ch. 4: Bank Supervision",
                   "https://www.fdic.gov/resources/publications/crisis-response/book/crisis-response-chapter-4.pdf"),
}

# metric: a column of the dashboard frame; op: ">=" or "<=" or "<"; severity 1 (watch) .. 3 (critical)
FLAGS = [
    dict(id="pca_critical", label="Tangible capital at or below 2% (PCA critically undercapitalized)", camels="C",
         metric="leverage_ratio", op="<=", threshold=0.02, severity=3, basis="law/regulation",
         sources=["pca_statute", "pca_manual"],
         supervisor="Receivership or conservatorship decision within 90 days unless another action better protects "
                    "the deposit insurance fund; FDIC resolution staff begin marketing the bank to acquirers.",
         bank="Find an acquirer or new capital immediately; the window is measured in weeks."),
    dict(id="pca_under", label="Leverage ratio below 4% (PCA undercapitalized)", camels="C",
         metric="leverage_ratio", op="<", threshold=0.04, severity=3, basis="law/regulation",
         sources=["pca_statute", "pca_manual", "brokered"],
         supervisor="Capital restoration plan due within 45 days; asset growth restricted; no brokered deposits; "
                    "no dividends or management fees; closer monitoring and possible PCA directive.",
         bank="Raise capital, shrink the balance sheet, stop dividends, submit a credible capital plan."),
    dict(id="pca_sig_under", label="Leverage ratio below 3% (PCA significantly undercapitalized)", camels="C",
         metric="leverage_ratio", op="<", threshold=0.03, severity=3, basis="law/regulation",
         sources=["pca_statute", "pca_levels", "pca_manual"],
         supervisor="At least one PCA directive: recapitalize (sell shares or be acquired), restrict affiliate "
                    "transactions and deposit rates, possibly replace directors or senior officers; senior "
                    "executive pay restricted.",
         bank="Recapitalize or find a merger partner now; expect board and management changes."),
    # Risk-based PCA lines changed on 2015-01-01 (Basel III). eras = [(first report date, threshold or None)]:
    # each report is judged by the rule in force on its date, and the threshold applied is stored with the flag.
    dict(id="pca_t1rbc_under", label="Tier 1 risk-based capital below the PCA undercapitalized line (6%; 4% before 2015)",
         camels="C", metric="tier1_rbc", op="<", threshold=0.06, eras=[("2001-01-01", 0.04), ("2015-01-01", 0.06)],
         severity=3, basis="law/regulation", sources=["pca_statute", "pca_levels", "pca_levels_2014", "pca_manual"],
         supervisor="Capital restoration plan due within 45 days; asset growth restricted; no brokered deposits; "
                    "no dividends or management fees.",
         bank="Raise capital or shed risk-weighted assets; submit a credible capital plan."),
    dict(id="pca_t1rbc_sig_under", label="Tier 1 risk-based capital below the significantly undercapitalized line (4%; 3% before 2015)",
         camels="C", metric="tier1_rbc", op="<", threshold=0.04, eras=[("2001-01-01", 0.03), ("2015-01-01", 0.04)],
         severity=3, basis="law/regulation", sources=["pca_statute", "pca_levels", "pca_levels_2014", "pca_manual"],
         supervisor="At least one PCA directive: recapitalization, restrictions on affiliates and deposit rates, "
                    "possible dismissal of directors or officers.",
         bank="Recapitalize or merge; the bank is one step from the critically undercapitalized line."),
    dict(id="pca_total_rbc_under", label="Total risk-based capital below 8% (PCA undercapitalized)", camels="C",
         metric="total_rbc", op="<", threshold=0.08, severity=3, basis="law/regulation",
         sources=["pca_statute", "pca_levels", "pca_levels_2014", "pca_manual"],
         supervisor="Capital restoration plan due within 45 days; asset growth restricted; no brokered deposits; "
                    "no dividends or management fees.",
         bank="Raise capital, add to reserves only where justified, shrink risk-weighted assets."),
    dict(id="pca_total_rbc_sig_under", label="Total risk-based capital below 6% (PCA significantly undercapitalized)",
         camels="C", metric="total_rbc", op="<", threshold=0.06, severity=3, basis="law/regulation",
         sources=["pca_statute", "pca_levels", "pca_levels_2014", "pca_manual"],
         supervisor="At least one PCA directive: recapitalization, restrictions on affiliates and deposit rates, "
                    "possible dismissal of directors or officers.",
         bank="Recapitalize or merge."),
    dict(id="pca_cet1_under", label="Common equity Tier 1 below 4.5% (PCA undercapitalized; measure exists from 2015)",
         camels="C", metric="cet1", op="<", threshold=0.045, eras=[("2001-01-01", None), ("2015-01-01", 0.045)],
         severity=3, basis="law/regulation", sources=["pca_statute", "pca_levels", "pca_manual"],
         supervisor="Capital restoration plan due within 45 days; asset growth restricted; no brokered deposits; "
                    "no dividends or management fees.",
         bank="Raise common equity; retain all earnings."),
    dict(id="pca_cet1_sig_under", label="Common equity Tier 1 below 3% (PCA significantly undercapitalized; from 2015)",
         camels="C", metric="cet1", op="<", threshold=0.03, eras=[("2001-01-01", None), ("2015-01-01", 0.03)],
         severity=3, basis="law/regulation", sources=["pca_statute", "pca_levels", "pca_manual"],
         supervisor="At least one PCA directive: recapitalization, restrictions on affiliates and deposit rates, "
                    "possible dismissal of directors or officers.",
         bank="Recapitalize or merge."),
    dict(id="pca_not_well", label="Leverage ratio below 5% (not well capitalized)", camels="C",
         metric="leverage_ratio", op="<", threshold=0.05, severity=2, basis="law/regulation",
         sources=["pca_statute", "brokered", "rate_cap"],
         supervisor="Brokered deposits need an FDIC waiver and deposit rates are capped; heightened review of "
                    "the capital plan at the next exam.",
         bank="Retain earnings, slow growth, plan capital before losses arrive."),
    dict(id="texas_ratio", label="Bad loans exceed capital + reserves (Texas ratio >= 100%)", camels="A",
         metric="texas_ratio", op=">=", threshold=1.0, severity=3, basis="industry rule of thumb",
         sources=["cole_white", "clv"],
         supervisor="Asset-quality downgrade; informal or formal action requiring a problem-asset reduction plan "
                    "and adequate loan-loss reserves.",
         bank="Build reserves, work out or sell problem loans, stop new lending in the stressed segment."),
    dict(id="npl_high", label="Noncurrent loans >= 5% of loans", camels="A",
         metric="npl_ratio", op=">=", threshold=0.05, severity=2, basis="industry rule of thumb",
         sources=["clv"],
         supervisor="Targeted loan review at the next exam; require a classified-asset reduction plan.",
         bank="Strengthen collections and workout staff; reassess the reserve."),
    dict(id="losing_money", label="Losing money (negative return on assets)", camels="E",
         metric="roa", op="<", threshold=0.0, severity=2, basis="industry rule of thumb",
         sources=["clv"],
         supervisor="Earnings downgrade; require a profit plan and budget; restrict dividends.",
         bank="Cut costs, reprice loans and deposits, stop dividends to preserve capital."),
    dict(id="construction_conc", label="Construction & land loans >= 100% of capital", camels="A",
         metric="construction_to_capital", op=">=", threshold=1.0, severity=2, basis="interagency guidance",
         sources=["cre_2006"],
         supervisor="Concentration review: heightened risk management, stress testing and capital commensurate "
                    "with the concentration.",
         bank="Set concentration limits, stress-test the portfolio, slow new construction lending."),
    dict(id="cre_conc", label="Commercial real estate >= 300% of capital and grew >= 50% in 3 years", camels="A",
         metric="cre_conc_flag", op=">=", threshold=1.0, severity=2, basis="interagency guidance",
         sources=["cre_2006"],
         supervisor="Concentration review per the 2006 guidance; may require additional capital.",
         bank="Diversify, sell participations, hold more capital against the concentration."),
    dict(id="rapid_growth", label="Loans grew >= 25% in a year", camels="M",
         metric="loan_growth_1y", op=">=", threshold=0.25, severity=1, basis="research",
         sources=["svb_mlr", "crisis_ch4"],
         supervisor="Check that risk management and funding kept pace (a recurring finding in failed-bank reviews).",
         bank="Match growth to controls, staffing and stable funding."),
    dict(id="brokered_heavy", label="Brokered deposits >= 10% of deposits", camels="L",
         metric="brokered_share", op=">=", threshold=0.10, severity=1, basis="research",
         sources=["brokered", "crisis_ch4"],
         supervisor="Liquidity review; brokered funding becomes restricted if capital falls below well capitalized.",
         bank="Replace hot money with core deposits; build a contingency funding plan."),
    dict(id="uninsured_heavy", label="Uninsured deposits >= 50% of deposits", camels="L",
         metric="uninsured_share", op=">=", threshold=0.50, severity=2, basis="research",
         sources=["jmps", "svb_mlr", "sbny_mlr"],
         supervisor="Liquidity downgrade if concentrated; require a tested contingency funding plan and "
                    "pre-pledged collateral at the discount window.",
         bank="Diversify depositors, pre-position collateral at the Federal Reserve and FHLB, test the plan."),
    dict(id="hidden_losses", label="Unrealized securities losses >= 50% of equity", camels="S",
         metric="unrealized_loss_equity", op=">=", threshold=0.50, severity=2, basis="research",
         sources=["jmps", "irr_faq", "rms_7_1"],
         supervisor="Sensitivity downgrade; require interest-rate stress tests (+300/+400 bp) and an IRR "
                    "reduction plan.",
         bank="Hedge rate risk, shorten securities duration, raise capital before losses are realized."),
    dict(id="mv_capital_low", label="Hidden held-to-maturity losses push equity to <= 2% of assets", camels="S",
         metric="htm_pushes_below_2pct", op=">=", threshold=1.0, severity=3, basis="research",
         sources=["jmps", "svb_mlr"],
         supervisor="Treat as a market-value solvency problem: liquidity and capital planning now, not at the "
                    "next exam.",
         bank="Raise capital and secure contingent funding before depositors notice."),
    dict(id="thin_liquidity", label="Cash + securities cover < 50% of uninsured deposits", camels="L",
         metric="uninsured_coverage", op="<", threshold=0.50, severity=1, basis="research",
         sources=["jmps", "sbny_fdic"],
         supervisor="Liquidity review; test whether the bank could meet a fast run.",
         bank="Hold more liquid assets or pledge collateral for borrowing capacity."),
]

TIERS = [(99, "Critical"), (95, "High"), (80, "Elevated"), (0, "Normal")]
TIER_ACTIONS = {
    "Critical": "Escalate: formal action and PCA readiness; resolution staff begin contingency planning.",
    "High": "Accelerate the next exam or a targeted visitation; informal action (board resolution or MOU).",
    "Elevated": "Enhanced off-site monitoring; ask management about the flagged areas.",
    "Normal": "Routine supervision.",
}


def tier(score: float) -> str:
    return next(name for cut, name in TIERS if score >= cut)


def thresholds(f: dict, frame: pd.DataFrame) -> pd.Series:
    """The threshold in force for each row: fixed, or by report date for rules that changed (eras)."""
    if "eras" not in f:
        return pd.Series(f["threshold"], index=frame.index, dtype=float)
    t = pd.Series(float("nan"), index=frame.index, dtype=float)
    for start, value in f["eras"]:
        t[frame["REPDTE"] >= pd.Timestamp(start)] = float("nan") if value is None else value
    return t


def breached(frame: pd.DataFrame) -> pd.DataFrame:
    """Long table of (row index, flag id, the bank's value, the threshold applied) for every indicator breached."""
    out = []
    for f in FLAGS:
        v = pd.to_numeric(frame[f["metric"]], errors="coerce").astype(float)
        t = thresholds(f, frame)
        m = {">=": v >= t, "<=": v <= t, "<": v < t}[f["op"]]
        hit = m.fillna(False).values
        out.append(pd.DataFrame({"row": frame.index[hit], "flag_id": f["id"], "severity": f["severity"],
                                 "value": v[hit].values, "threshold": t[hit].values}))
    return pd.concat(out, ignore_index=True)


def catalog() -> pd.DataFrame:
    rows = []
    for f in FLAGS:
        titles = "; ".join(SOURCES[s][0] for s in f["sources"])
        urls = " ".join(SOURCES[s][1] for s in f["sources"])
        rows.append({k: f[k] for k in ["id", "label", "camels", "metric", "op", "threshold", "severity", "basis",
                                       "supervisor", "bank"]} | {"source_titles": titles, "source_urls": urls})
    return pd.DataFrame(rows)


def write_docs(path=None) -> None:
    """Regenerate the indicator table in docs/INDICATORS.md from FLAGS (intro and tier sections are kept)."""
    from pathlib import Path
    path = path or Path(__file__).resolve().parents[1] / "docs" / "INDICATORS.md"
    text = path.read_text()
    head, rest = text.split("| Indicator |", 1)
    tail = rest[rest.index("\n## "):]
    rows = ["| Indicator | Threshold basis | CAMELS | Typical supervisory step | What the bank can do | Sources |",
            "|---|---|---|---|---|---|"]
    for f in FLAGS:
        src = "; ".join(f"[{SOURCES[s][0]}]({SOURCES[s][1]})" for s in f["sources"])
        rows.append(f"| {f['label']} | {f['basis']} | {f['camels']} | {f['supervisor']} | {f['bank']} | {src} |")
    path.write_text(head + "\n".join(rows) + "\n" + tail)


if __name__ == "__main__":
    write_docs()
    print(f"docs/INDICATORS.md: {len(FLAGS)} indicators")
