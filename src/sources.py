"""Single source of truth: data sources, study window, Call Report fields and label rules.

Everything here is public data. Nothing imports a bank name into the modeling panel: banks are keyed by FDIC
certificate number (CERT) only. Names are joined *only* for banks that actually failed (see docs/SCOPE.md).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
PROCESSED = DATA / "processed"
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"

# Generic client name (workspace rule: no personal details in requests).
USER_AGENT = "bank-early-warning/0.1 (+contact@willieman.com)"

FDIC_API = "https://api.fdic.gov/banks"
URLS = {
    # Quarterly Call Report financials, one row per insured institution per quarter (BankFind "financials").
    "financials": f"{FDIC_API}/financials",
    # Failures and assistance transactions since 1934 (RESTYPE = FAILURE | ASSISTANCE).
    "failures": f"{FDIC_API}/failures",
    # Field dictionary for the financials endpoint (titles/definitions).
    "financials_dictionary": f"{FDIC_API}/docs/risview_properties.yaml",
    # FRED series as CSV (no API key needed). Context only, not model features.
    "fred_csv": "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}",
    # Institutions table (OCC charter number CHARTER, OTS docket DOCKET) to join enforcement actions to CERT.
    "institutions": f"{FDIC_API}/institutions",
    # Public enforcement actions (docs/ENFORCEMENT_SCOPE.md). OCC: national banks + federal savings banks
    # (thrifts after 2011-07-21); one JSON call returns every institution action. OTS: thrift orders before 2011.
    "occ_actions": "https://apps.occ.gov/EASearch/api/WebSearch/Actions",
    "ots_orders": "https://occ.gov/static/ots/enforcement/ots-enforcement-order-listing.xlsx",
}

# ---- Study window (hard scope rule: nothing after 2023) -------------------------------------------------
FIRST_QUARTER = date(2001, 3, 31)
LAST_DATA_QUARTER = date(2023, 12, 31)   # last Call Report we download
LAST_OUTCOME_DATE = date(2023, 12, 31)   # last failure date we look at
# A row is only labeled if its whole outcome window ends on or before LAST_OUTCOME_DATE, so the last
# *scored* quarter is 2022Q4 for a 4-quarter horizon. No bank is scored on anything after 2023.

# ---- Forward test (docs/FORWARD_TEST.md, pre-registered): model frozen at the end of 2023, scored on reports
# first public in 2024+ whose outcome window closed by the as-of date. Kept apart from the study's data
# (data/raw/forward); results are aggregates + failed banks only (never per-bank rows for survivors).
FORWARD_FIRST_REPORT = date(2023, 12, 31)   # first report public in 2024 (2024-02-14)
FORWARD_LAST_REPORT = date(2025, 9, 30)     # window closes 2026-11-14
FORWARD_OUTCOME_ASOF = date(2026, 11, 24)   # failures list pulled on this date
FORWARD_RAW = RAW / "forward"

# ---- Label rules ---------------------------------------------------------------------------------------
# Call Reports are due ~30 days after quarter end (35 for some filers); a reader sees quarter Q around
# Q + 45 days. A failure inside that gap could not have been predicted from that report -> row dropped.
REPORT_LAG_DAYS = 45
HORIZON_DAYS = 365          # "fails within the next year after the report is public"
FAILURE_RESTYPE = "FAILURE"  # exclude open-bank ASSISTANCE transactions

# ---- Call Report fields (BankFind financials). Dollar fields are $ thousands; *_PCT fields are percents. --
FIELDS = {
    "CERT": "FDIC certificate number (bank id)",
    "REPDTE": "report date (quarter end, YYYYMMDD)",
    "STALP": "state",
    # size / capital
    "ASSET": "total assets",
    "EQ": "total bank equity capital (GAAP; includes AOCI, so AFS securities losses are already in it)",
    "RBC1AAJ": "Tier 1 leverage ratio, PCA (%) (regulatory; most banks exclude AOCI)",
    "IDT1RWAJR": "Tier 1 risk-based capital ratio (%)",
    "RBCRWAJ": "total risk-based capital ratio, PCA (%)",
    "IDT1CER": "common equity Tier 1 (CET1) ratio (%); reported from 2015 (Basel III), 0 before",
    # asset quality
    "LNLSGR": "gross loans and leases",
    "LNLSNET": "net loans and leases",
    "NCLNLS": "noncurrent loans (90+ days past due + nonaccrual)",
    "P3ASSET": "30-89 days past due / total assets (%)",
    "NAASSET": "nonaccrual / total assets (%)",
    "LNATRES": "allowance for loan and lease losses",
    "NTLNLSR": "net charge-offs / loans, annualized (%)",
    # earnings
    "ROA": "return on assets, annualized (%)",
    "NIMY": "net interest margin, annualized (%)",
    "EINTEXP": "total interest expense, year to date",
    "INTINC": "total interest income, year to date",
    # loan mix / concentration
    "LNRECONS": "construction and land development loans",
    "LNRENRES": "nonfarm nonresidential (commercial) real estate loans",
    "LNREMULT": "multifamily real estate loans",
    "LNRERES": "1-4 family residential loans",
    "LNCI": "commercial and industrial loans",
    "LNCON": "consumer loans",
    # loan book by type (bank-detail drill-down): noncurrent balances and net charge-offs (charge-offs are
    # year to date: annualize by quarter). Field names checked against the API dictionary (risview_properties.yaml).
    "NCRECONS": "noncurrent construction & land development loans",
    "NCRENRES": "noncurrent nonfarm nonresidential RE loans",
    "NCREMULT": "noncurrent multifamily RE loans",
    "NCRERES": "noncurrent 1-4 family RE loans",
    "NCCI": "noncurrent C&I loans",
    "NCCON": "noncurrent consumer loans",
    "NTRECONS": "net charge-offs, construction RE (YTD)",
    "NTRENRES": "net charge-offs, nonfarm nonresidential RE (YTD)",
    "NTREMULT": "net charge-offs, multifamily RE (YTD)",
    "NTRERES": "net charge-offs, 1-4 family RE (YTD)",
    "NTCI": "net charge-offs, C&I (YTD)",
    "NTCON": "net charge-offs, consumer (YTD)",
    # funding / liquidity
    "DEP": "total deposits",
    "DEPUNINS": "estimated uninsured deposits in DOMESTIC offices",
    "DEPFOR": "deposits in foreign offices (not FDIC-insured; 0/blank for most banks)",
    "BRO": "brokered deposits",
    "VOLIAB": "volatile (noncore) liabilities",
    "COREDEP": "core deposits",
    "OTHBFHLB": "Federal Home Loan Bank advances",
    "CHBAL": "cash and balances due from depository institutions",
    # securities (interest-rate module)
    "SC": "total securities",
    "SCAA": "available-for-sale securities, amortized cost",
    "SCAF": "available-for-sale securities, fair value",
    "SCHA": "held-to-maturity securities, amortized cost",
    "SCHF": "held-to-maturity securities, fair value",
}

# FRED context series (charts only).
FRED_SERIES = {
    "FEDFUNDS": "effective federal funds rate (monthly, %)",
    "DGS10": "10-year Treasury constant maturity (daily, %)",
    "DGS2": "2-year Treasury constant maturity (daily, %)",
}


def quarters(first: date = FIRST_QUARTER, last: date = LAST_DATA_QUARTER) -> list[date]:
    """Quarter-end dates from first to last inclusive."""
    ends = [(3, 31), (6, 30), (9, 30), (12, 31)]
    out = []
    for y in range(first.year, last.year + 1):
        for m, d in ends:
            q = date(y, m, d)
            if first <= q <= last:
                out.append(q)
    return out
