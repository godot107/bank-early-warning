"""Public enforcement actions as an early-warning signal (scope and predictions: docs/ENFORCEMENT_SCOPE.md).

    python src/enforcement.py fetch   # OCC actions (JSON) + OTS order list (xlsx) + BankFind institutions -> data/raw/enforcement
    python src/enforcement.py run     # -> reports/enforcement.json + reports/ENFORCEMENT.md

Coverage: OCC (national banks; federal savings banks after 2011-07-21) and OTS (thrifts before 2011-07-21). The FDIC
and Federal Reserve sources could not be downloaded cleanly (phase 0 spike, see the report), so state banks are out.

Every feature is as-of the report's availability date and uses only actions already public: public date = issue
date + PUBLIC_LAG_DAYS (the OCC releases actions monthly). Outputs hold aggregates and failed banks only; no
survivor's name, CERT or pseudonym leaves this script (docs/SCOPE.md). Nothing goes to SQL, Power BI or the chat.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from panel import ALL_FEATURES  # noqa: E402
from sources import PROCESSED, RAW, REPORTS, URLS  # noqa: E402

ENF_RAW = RAW / "enforcement"
UA = {"User-Agent": "bank-early-warning research (contact@willieman.com)"}
PUBLIC_LAG_DAYS = 60                 # fixed in the scope; sensitivity 30 / 90
OTS_OPEN_YEARS = 3                   # OTS list has few terminations: an order without one counts as open 3 years
OTS_END = pd.Timestamp("2011-07-21")
ERAS = {"2005-07": (2005, 2007), "2008-12": (2008, 2012), "2013-22": (2013, 2022)}
OCC_LEVEL = {"FA": 1, "C&D": 2, "SASO": 2, "PCAD": 3, "CD": 3}
OTS_LEVEL = {"Supervisory Agreement": 1, "Amended Supervisory Agreements": 1, "Cease and Desist": 2,
             "Amended Orders to Cease and Desist": 2, "Prompt Corrective Action": 3, "Capital Directives": 3}
OTS_TERM = {"Termination of Cease and Desist": 2, "Termination of Supervisory Agreement": 1,
            "Termination of Prompt Corrective Action": 3}
COMPLIANCE = re.compile(r"bank secrecy|bsa|anti-money|aml|ofac|consumer|flood|fair lending|community reinvestment|cra\b|"
                        r"udap|truth in|respa|hmda|privacy|military|scra|fair credit|electronic fund", re.I)
LEVEL_NAME = {1: "formal/supervisory agreement", 2: "cease-and-desist / consent order", 3: "PCA or capital directive"}


# ---------------------------------------------------------------- fetch
def fetch() -> None:
    ENF_RAW.mkdir(parents=True, exist_ok=True)
    r = requests.get(URLS["occ_actions"], params={"q": "", "pg": 1, "pgsz": 25, "instOnly": "true"}, headers=UA, timeout=300)
    r.raise_for_status()
    occ = r.json()
    if len(occ) < 2000:
        raise RuntimeError(f"OCC returned only {len(occ)} institution actions")
    (ENF_RAW / "occ_actions.json").write_text(json.dumps(occ))
    r = requests.get(URLS["ots_orders"], headers=UA, timeout=300)
    r.raise_for_status()
    (ENF_RAW / "ots_orders.xlsx").write_bytes(r.content)
    from fetch import _paged
    inst = _paged(URLS["institutions"], "CERT:[1 TO 999999]", "CERT,CHARTER,DOCKET,FED_RSSD,BKCLASS,CHRTAGNT", "CERT")
    inst.to_parquet(ENF_RAW / "institutions.parquet", index=False)
    print(f"OCC {len(occ)} institution actions, OTS list {len(r.content):,} bytes, institutions {len(inst):,}")


# ---------------------------------------------------------------- actions table
def _num(s):
    return pd.to_numeric(s, errors="coerce")


def actions(lag_days: int = PUBLIC_LAG_DAYS, drop_compliance_only: bool = False) -> tuple[pd.DataFrame, dict]:
    """One row per safety-and-soundness action: regulator, CERT, level, issued, public, term_public."""
    lag = pd.Timedelta(days=lag_days)
    inst = pd.read_parquet(ENF_RAW / "institutions.parquet")
    inst["CHARTER"], inst["DOCKET"] = _num(inst["CHARTER"]), _num(inst["DOCKET"])
    by_charter = inst[inst["CHARTER"] > 0].drop_duplicates("CHARTER", keep=False).set_index("CHARTER")["CERT"]
    by_docket = inst[inst["DOCKET"] > 0].drop_duplicates("DOCKET", keep=False).set_index("DOCKET")["CERT"]
    stats = {}

    o = pd.DataFrame(json.loads((ENF_RAW / "occ_actions.json").read_text()))
    o = o[o["EnforcementTypeCode"].isin(OCC_LEVEL) & o["CompleteDate"].notna()].copy()
    o["compliance_only"] = o["SubjectMatterAssociations"].fillna("").map(
        lambda s: bool(s) and all(COMPLIANCE.search(x) for x in s.split("|") if x.strip()))
    o["CERT"] = o["CharterNumber"].map(by_charter)
    stats["occ_actions"], stats["occ_matched"] = len(o), int(o["CERT"].notna().sum())
    occ = pd.DataFrame({"regulator": "OCC", "CERT": o["CERT"], "level": o["EnforcementTypeCode"].map(OCC_LEVEL),
                        "issued": pd.to_datetime(o["CompleteDate"].str[:10]),
                        "term": pd.to_datetime(o["TerminationDate"].str[:10], errors="coerce"),
                        "compliance_only": o["compliance_only"]})

    t = pd.read_excel(ENF_RAW / "ots_orders.xlsx")
    t = t[t["First Name"].isna() & t["Last Name"].isna()].copy()          # institution orders only
    t["issued"] = pd.to_datetime(t["Issue Date"]).dt.normalize()
    t["CERT"] = _num(t["Docket Number"]).map(by_docket)
    orders = t[t["Type Description"].isin(OTS_LEVEL)].copy()
    terms = t[t["Type Description"].isin(OTS_TERM)].copy()
    stats["ots_orders"], stats["ots_matched"] = len(orders), int(orders["CERT"].notna().sum())
    orders["level"] = orders["Type Description"].map(OTS_LEVEL)
    orders["term"] = pd.NaT
    terms["level"] = terms["Type Description"].map(OTS_TERM)
    for _, x in terms.dropna(subset=["CERT"]).iterrows():   # a termination closes the latest earlier open order of its level
        m = (orders["CERT"] == x["CERT"]) & (orders["level"] == x["level"]) & (orders["issued"] < x["issued"]) & orders["term"].isna()
        if m.any():
            orders.loc[orders[m]["issued"].idxmax(), "term"] = x["issued"]
    stats["ots_terminations_recorded"] = int(orders["term"].notna().sum())
    orders["term"] = orders["term"].fillna(orders["issued"] + pd.DateOffset(years=OTS_OPEN_YEARS))
    ots = pd.DataFrame({"regulator": "OTS", "CERT": orders["CERT"], "level": orders["level"], "issued": orders["issued"],
                        "term": orders["term"], "compliance_only": False})

    a = pd.concat([occ, ots], ignore_index=True).dropna(subset=["CERT"])
    if drop_compliance_only:
        a = a[~a["compliance_only"]]
    a["CERT"] = a["CERT"].astype(int)
    a["public"] = a["issued"] + lag
    a["term_public"] = a["term"] + lag
    stats["supervised_certs"] = len(supervised_certs())
    stats["actions_outside_universe"] = int((~a["CERT"].isin(supervised_certs())).sum())   # e.g. later charter conversions
    return a.reset_index(drop=True), stats


SUPERVISED_CLASSES = {"N", "SB", "SL"}   # national banks (OCC), federal savings banks (OTS then OCC), S&Ls (OTS before 2011)


def supervised_certs() -> set[int]:
    """Banks whose charter class put them under the OCC or OTS. BankFind DOCKET is also filled for many state banks,
    so it can't define the universe; the class is the bank's latest, so a charter conversion is a known approximation."""
    inst = pd.read_parquet(ENF_RAW / "institutions.parquet")
    return set(inst.loc[inst["BKCLASS"].isin(SUPERVISED_CLASSES), "CERT"].astype(int))


# ---------------------------------------------------------------- as-of features
def add_features(p: pd.DataFrame, a: pd.DataFrame) -> pd.DataFrame:
    """under_order, order_level, years_under_order, escalated_2y, resolved_2y as of each row's `available` date."""
    p = p.copy()
    m = p[["CERT", "available"]].reset_index().merge(a[["CERT", "level", "public", "term_public"]], on="CERT")
    m = m[m["public"] <= m["available"]]                                    # nothing used before it was public
    is_open = m["term_public"].isna() | (m["term_public"] > m["available"])
    op = m[is_open]
    g = op.groupby("index")
    for c in ["under_order", "order_level", "years_under_order", "escalated_2y", "resolved_2y"]:
        p[c] = 0.0
    p.loc[g.size().index, "under_order"] = 1.0
    p.loc[g["level"].max().index, "order_level"] = g["level"].max()
    first = g["public"].min()
    p.loc[first.index, "years_under_order"] = ((p.loc[first.index, "available"] - first).dt.days / 365).clip(upper=10)
    two = pd.DateOffset(years=2)
    recent = m[m["public"] > m["available"] - two].groupby("index")["level"].max()
    older = m[m["public"] <= m["available"] - two].groupby("index")["level"].max()
    esc = recent.to_frame("r").join(older.to_frame("o"), how="inner")
    p.loc[esc.index[esc["r"] > esc["o"]], "escalated_2y"] = 1.0
    res = m[(~is_open) & (m["term_public"] > m["available"] - two)].groupby("index").size().index
    p.loc[res, "resolved_2y"] = 1.0
    p.loc[p["under_order"] == 1, "resolved_2y"] = 0.0
    return p


ENF_FEATURES = ["under_order", "order_level", "years_under_order", "escalated_2y", "resolved_2y"]


# ---------------------------------------------------------------- analyses
def _era(q: pd.Series) -> pd.Series:
    y = q.dt.year
    return pd.Series(np.select([(y >= lo) & (y <= hi) for lo, hi in ERAS.values()], list(ERAS), "other"), index=q.index)


def study_panel(a: pd.DataFrame) -> pd.DataFrame:
    """Study panel (labeled rows) for supervised banks, with the dashboard's walk-forward risk score + tier."""
    import score
    p = pd.read_parquet(PROCESSED / "panel.parquet")
    wf = pd.read_parquet(PROCESSED / "forward_walk_forward_logodds.parquet")   # walk-forward credit log-odds, all banks
    p = p.join(wf)
    s = p[p["logodds"].notna()].copy()
    s["credit_prob"] = s["logodds"]                       # rank-only use inside risk_columns
    score.risk_columns(s)                                 # tier among ALL banks in the quarter
    p = p.join(s[["risk_score", "tier"]])
    p = p[p["CERT"].isin(supervised_certs())]
    return add_features(p, a)


def univariate(p: pd.DataFrame) -> dict:
    lab = p[p["labeled"]]
    out = {"bank_quarters": len(lab), "failing_bank_quarters": int(lab["y"].sum()),
           "failed_banks": int(lab.loc[lab["y"] == 1, "CERT"].nunique()), "by_level": {}}
    for lv in [0, 1, 2, 3]:
        s = lab[lab["order_level"] == lv]
        out["by_level"][LEVEL_NAME.get(lv, "no open order")] = {"bank_quarters": len(s), "fail_rate": round(float(s["y"].mean()), 5),
                                                                 "failing_bank_quarters": int(s["y"].sum())}
    u = lab["under_order"] == 1
    out["under_order"] = {"share": round(float(u.mean()), 4), "fail_rate": round(float(lab.y[u].mean()), 5),
                          "fail_rate_not": round(float(lab.y[~u].mean()), 5), "lift": round(float(lab.y[u].mean() / lab.y.mean()), 1),
                          "failing_bq_under_order": round(float(u[lab.y == 1].mean()), 3)}
    for c in ["escalated_2y", "resolved_2y"]:
        s = lab[c] == 1
        out[c] = {"bank_quarters": int(s.sum()), "fail_rate": round(float(lab.y[s].mean()), 5) if s.any() else None}
    fb = lab[lab["y"] == 1].groupby("CERT")["under_order"].max()
    out["failed_banks_under_order_in_final_year"] = [int(fb.sum()), int(len(fb))]
    return out


def feature_test(p: pd.DataFrame) -> dict:
    """Option 2: add the features to the logistic model in the study walk-forward (supervised banks only)."""
    from split import walk_forward
    from train import WF_YEARS, logit, metrics
    res = {}
    for name, feats in [("model", ALL_FEATURES), ("model_plus_enforcement", ALL_FEATURES + ENF_FEATURES)]:
        ys, ss, qs = [], [], []
        for _, tr, te in walk_forward(p, WF_YEARS):
            fe, m = logit(feats)
            m.fit(tr[fe], tr["y"])
            ys.append(te["y"]), ss.append(pd.Series(m.decision_function(te[fe]), index=te.index)), qs.append(te["REPDTE"])
        y, s, q = pd.concat(ys), pd.concat(ss), pd.concat(qs)
        e = _era(q)
        res[name] = {"pooled": metrics(y, s, q), **{k: metrics(y[e == k], s[e == k], q[e == k]) for k in ERAS}}
    d = {k: round(res["model_plus_enforcement"][k]["recall_top1pct"] - res["model"][k]["recall_top1pct"], 3) for k in ERAS}
    res["delta_recall_top1pct"] = d
    res["keep_rule_met"] = bool(d["2008-12"] >= 0.03 and d["2013-22"] >= 0.03)
    return res


def screen_test(p: pd.DataFrame) -> dict:
    """Option 1: a separate flag beside the tier. 'High+ OR under order' vs High+ alone (walk-forward tiers)."""
    lab = p[p["labeled"] & p["risk_score"].notna()]
    out = {}
    for k, (lo, hi) in {**ERAS, "pooled": (2005, 2022)}.items():
        s = lab[(lab["REPDTE"].dt.year >= lo) & (lab["REPDTE"].dt.year <= hi)]
        high = s["risk_score"] >= 95
        both = high | (s["under_order"] == 1)
        f = s["y"] == 1
        out[k] = {"high_flag_rate": round(float(high.mean()), 4), "high_recall": round(float(high[f].mean()), 3),
                  "screen_flag_rate": round(float(both.mean()), 4), "screen_recall": round(float(both[f].mean()), 3),
                  "order_only_catches": int((~high & both & f).sum()), "failing_bank_quarters": int(f.sum())}
    return out


def lead_time(p: pd.DataFrame, a: pd.DataFrame) -> dict:
    """For failed supervised banks: first public order vs first High+ tier, within the 3 years before failure."""
    from panel import failures_table
    f = failures_table(RAW)[["CERT", "FAILDATE"]]
    f = f[(f["FAILDATE"] >= "2006-01-01") & (f["FAILDATE"] <= "2023-12-31") & f["CERT"].isin(supervised_certs())]
    rows = []
    for _, b in f.iterrows():
        lo = b["FAILDATE"] - pd.DateOffset(years=3)
        r = p[(p["CERT"] == b["CERT"]) & (p["available"] >= lo) & (p["available"] < b["FAILDATE"])]
        hi = r.loc[r["risk_score"] >= 95, "available"].min()
        o = a[(a["CERT"] == b["CERT"]) & (a["public"] < b["FAILDATE"]) & (a["term_public"].isna() | (a["term_public"] > lo))]
        od = max(o["public"].min(), lo) if len(o) else pd.NaT
        rows.append({"year": b["FAILDATE"].year, "order": od, "high": hi, "fail": b["FAILDATE"]})
    d = pd.DataFrame(rows)
    out = {}
    for k, (lo, hi) in {"2008-12": (2008, 2012), "2013-23": (2013, 2023), "2006-07": (2006, 2007)}.items():
        s = d[(d["year"] >= lo) & (d["year"] <= hi)]
        both = s.dropna(subset=["order", "high"])
        out[k] = {"failed_banks": len(s), "with_order": int(s["order"].notna().sum()), "with_high": int(s["high"].notna().sum()),
                  "neither": int((s["order"].isna() & s["high"].isna()).sum()),
                  "order_first_share": round(float((both["order"] < both["high"]).mean()), 3) if len(both) else None,
                  "median_days_order_before_high": int((both["high"] - both["order"]).dt.days.median()) if len(both) else None,
                  "median_lead_days_order": int((s["fail"] - s["order"]).dt.days.median()) if s["order"].notna().any() else None,
                  "median_lead_days_high": int((s["fail"] - s["high"]).dt.days.median()) if s["high"].notna().any() else None}
    return out


def outcomes(a: pd.DataFrame) -> dict:
    """How OCC orders end (OCC records terminations); escalation and PCA/capital directives for OCC + OTS banks."""
    from panel import failures_table
    import forward
    f = pd.concat([failures_table(RAW)[["CERT", "FAILDATE"]], forward.forward_failures()[["CERT", "FAILDATE"]]]).drop_duplicates("CERT")
    x = a[(a["issued"] >= "2001-01-01") & (a["issued"] <= "2021-12-31")].merge(f, on="CERT", how="left")
    occ = x[x["regulator"] == "OCC"]
    failed = occ["FAILDATE"].notna() & (occ["FAILDATE"] >= occ["issued"]) & (occ["term"].isna() | (occ["term"] >= occ["FAILDATE"] - pd.Timedelta(days=14)))
    term = occ["term"].notna() & ~failed
    yrs = (occ.loc[term, "term"] - occ.loc[term, "issued"]).dt.days / 365
    out = {"occ_orders_2001_21": len(occ), "ended_in_failure": int(failed.sum()), "terminated": int(term.sum()),
           "years_to_termination_median": round(float(yrs.median()), 1),
           "years_to_termination_iqr": [round(float(v), 1) for v in yrs.quantile([.25, .75])],
           "years_order_to_failure_median": round(float(((occ.loc[failed, "FAILDATE"] - occ.loc[failed, "issued"]).dt.days / 365).median()), 1)}
    g = x.sort_values("issued").groupby("CERT")
    esc = g["level"].apply(lambda s: bool((s.cummax().diff() > 0).any()))
    fb = g["FAILDATE"].first().notna() & (g["FAILDATE"].first() >= g["issued"].min())
    top = g["level"].max() == 3
    out.update({"banks_with_orders": int(len(esc)), "escalated_banks": int(esc.sum()),
                "fail_rate_escalated": round(float(fb[esc].mean()), 3), "fail_rate_not_escalated": round(float(fb[~esc].mean()), 3),
                "banks_with_pca_or_capital_directive": int(top.sum()), "fail_rate_pca_or_capital_directive": round(float(fb[top].mean()), 3)})
    return out


def lag_sensitivity() -> dict:
    out = {}
    for lag in (30, 60, 90):
        a, _ = actions(lag)
        p = study_panel(a)
        out[str(lag)] = {"univariate": univariate(p)["under_order"], "screen_pooled": screen_test(p)["pooled"]}
    a, _ = actions(PUBLIC_LAG_DAYS, drop_compliance_only=True)
    p = study_panel(a)
    out["60_without_compliance_only"] = {"univariate": univariate(p)["under_order"], "screen_pooled": screen_test(p)["pooled"]}
    return out


def forward_check(a: pd.DataFrame) -> dict:
    """Frozen end-2023 risk score (src/forward_post.py) on reports 2023Q4-2025Q3; outcomes as of the latest bank list."""
    import forward
    import forward_post as fp
    fw = fp.scored_panel()
    fw = fw[fw["CERT"].isin(supervised_certs())]
    fails = pd.concat([forward.forward_failures()[["CERT", "NAME", "FAILDATE"]],
                       fp.post_failures().rename(columns={"NAME": "NAME"})[["CERT", "NAME", "FAILDATE"]]]).drop_duplicates("CERT")
    asof = pd.Timestamp((fp.POST_RAW / "banklist_asof.txt").read_text().strip())
    fw = fw.merge(fails[["CERT", "FAILDATE"]], on="CERT", how="left")
    fw["window_end"] = fw["available"] + pd.Timedelta(days=365)
    fw = fw[(fw["window_end"] <= asof) & ~(fw["FAILDATE"].notna() & (fw["FAILDATE"] <= fw["available"]))]
    fw["y"] = (fw["FAILDATE"].notna() & (fw["FAILDATE"] > fw["available"]) & (fw["FAILDATE"] <= fw["window_end"])).astype(int)
    fw = add_features(fw.reset_index(drop=True), a)
    high = fw["risk_score"] >= 95
    both = high | (fw["under_order"] == 1)
    f = fw["y"] == 1
    out = {"outcomes_asof": str(asof.date()), "bank_quarters": len(fw), "failing_bank_quarters": int(f.sum()),
           "high_flag_rate": round(float(high.mean()), 4), "high_recall": round(float(high[f].mean()), 3) if f.any() else None,
           "screen_flag_rate": round(float(both.mean()), 4), "screen_recall": round(float(both[f].mean()), 3) if f.any() else None,
           "under_order_fail_rate": round(float(fw.loc[fw.under_order == 1, "y"].mean()), 4),
           "failed_banks": []}
    for _, b in fails[fails["CERT"].isin(supervised_certs()) & (fails["FAILDATE"] >= "2024-01-01")].iterrows():
        lo = b["FAILDATE"] - pd.DateOffset(years=3)            # orders open at some point in the 3 years before failure
        o = a[(a["CERT"] == b["CERT"]) & (a["public"] < b["FAILDATE"]) & (a["term_public"].isna() | (a["term_public"] > lo))]
        r = fw[fw["CERT"] == b["CERT"]]
        out["failed_banks"].append({"bank": str(b["NAME"]), "failed": f"{b['FAILDATE']:%Y-%m-%d}",
                                    "first_public_order": f"{o['public'].min():%Y-%m-%d}" if len(o) else None,
                                    "strongest_order": LEVEL_NAME.get(int(o["level"].max())) if len(o) else None,
                                    "best_tier_in_window": r.loc[r["risk_score"].idxmax(), "tier"] if len(r) else None})
    return out


def ufb_tracker() -> dict:
    """United Fidelity Bank, fsb (failed 2026-11-27): Call Report vs the numeric minimums in its 2023 consent order
    (OCC AA-CE-2023-40, Article IV: leverage >= 9%, total capital >= 12%; brokered deposits restricted)."""
    import forward_post as fp
    from panel import load_financials
    from sources import FORWARD_RAW
    fin = pd.concat([load_financials(RAW), load_financials(FORWARD_RAW), load_financials(fp.POST_RAW)]).drop_duplicates(["CERT", "REPDTE"])
    u = fin[(fin["CERT"] == 29566) & (fin["REPDTE"] >= "2023-09-30")].sort_values("REPDTE")
    n = lambda c: _num(u[c])
    rows = pd.DataFrame({"report": u["REPDTE"].dt.strftime("%Y-%m-%d"), "leverage_pct": n("RBC1AAJ"), "total_capital_pct": n("RBCRWAJ"),
                         "brokered_pct_deposits": 100 * n("BRO") / n("DEP"), "multifamily_to_capital": n("LNREMULT") / (n("EQ") + n("LNATRES")),
                         "nonaccrual_pct_loans": 100 * n("NCLNLS") / n("LNLSGR"), "equity_m": n("EQ") / 1000}).round(2)
    return {"bank": "United Fidelity Bank, fsb (Evansville, IN)", "failed": "2026-11-27",
            "order": "OCC consent order 2023-10-31 (AA-CE-2023-40); PCA directives 2026-09-17 and 2026-09-29",
            "minimums": {"leverage_pct": 9, "total_capital_pct": 12},
            "rows": json.loads(rows.to_json(orient="records"))}


def run() -> dict:
    a, stats = actions()
    p = study_panel(a)
    r = {"settings": {"public_lag_days": PUBLIC_LAG_DAYS, "ots_open_years_without_termination": OTS_OPEN_YEARS,
                      "levels": LEVEL_NAME, "coverage": "OCC + OTS (FDIC and Federal Reserve sources not downloadable; see report)"},
         "join": stats, "univariate": univariate(p), "feature_test": feature_test(p), "screen_test": screen_test(p),
         "lead_time": lead_time(p, a), "outcomes": outcomes(a), "sensitivity": lag_sensitivity(),
         "forward": forward_check(a), "united_fidelity": ufb_tracker()}
    r["predictions"] = scorecard(r)
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "enforcement.json").write_text(json.dumps(r, indent=2, default=str))
    write_markdown(r)
    return r


def scorecard(r: dict) -> list[dict]:
    """The scope's predictions, checked mechanically. They were written for FDIC/Fed data; scored here on OCC + OTS
    (OCC data had been explored before they were written, OTS had not)."""
    sp, lt, oc, ft = r["screen_test"]["pooled"], r["lead_time"], r["outcomes"], r["feature_test"]
    gain = sp["screen_recall"] - sp["high_recall"]
    ratio = sp["screen_flag_rate"] / sp["high_flag_rate"]
    late, recent = lt["2008-12"]["order_first_share"], lt["2013-23"]["order_first_share"]
    return [
        {"n": 1, "prediction": "Banks under an order fail within a year at >= 5x the rest (FDIC/Fed banks)",
         "result": "not testable: FDIC/Fed data unavailable (OCC+OTS: " + f"{r['univariate']['under_order']['lift']}x)", "held": None},
        {"n": 2, "prediction": "As a model feature, enforcement does NOT meet the keep rule",
         "result": f"delta top-1% recall {ft['delta_recall_top1pct']['2008-12']:+.3f} (2008-12), {ft['delta_recall_top1pct']['2013-22']:+.3f} (2013-22)",
         "held": not ft["keep_rule_met"]},
        {"n": 3, "prediction": "'High+ OR under order' catches >= 8 points more failing bank-quarters, with <= 2x the flags",
         "result": f"+{100 * gain:.1f} points, {ratio:.2f}x the flags", "held": bool(gain >= 0.08 and ratio <= 2)},
        {"n": 4, "prediction": ">= 60% of banks that get a PCA or capital directive fail",
         "result": f"{100 * oc['fail_rate_pca_or_capital_directive']:.0f}% of {oc['banks_with_pca_or_capital_directive']}",
         "held": oc["fail_rate_pca_or_capital_directive"] >= 0.6},
        {"n": 5, "prediction": "2008-12: High+ usually comes before the order; 2013-22: the order usually comes first",
         "result": f"order first in {100 * late:.0f}% (2008-12) and {100 * recent:.0f}% (2013-23)",
         "held": bool(late < 0.5 and recent > 0.5)}]


# ---------------------------------------------------------------- report
def _pct(x, d=1):
    return "—" if x is None else f"{100 * x:.{d}f}%"


def write_markdown(r: dict) -> None:
    j, u, ft, sc, lt, oc, fw = r["join"], r["univariate"], r["feature_test"], r["screen_test"], r["lead_time"], r["outcomes"], r["forward"]
    L = ["# Enforcement actions as an early-warning signal", "",
         "Scope, feature definitions and predictions: [docs/ENFORCEMENT_SCOPE.md](../docs/ENFORCEMENT_SCOPE.md). Code: `src/enforcement.py`.",
         "", "## Coverage", "",
         f"- OCC actions (formal agreement, cease-and-desist/consent order, safety-and-soundness order, PCA directive, capital "
         f"directive): {j['occ_matched']:,} of {j['occ_actions']:,} matched to an FDIC cert by charter number.",
         f"- OTS orders (thrifts before 2011-07-21): {j['ots_matched']:,} of {j['ots_orders']:,} matched by OTS docket number. "
         f"Only {j['ots_terminations_recorded']} have a recorded termination; the rest count as open for {r['settings']['ots_open_years_without_termination']} years.",
         "- **FDIC and Federal Reserve actions are not included.** The FDIC orders site failed TLS certificate verification "
         "and the Federal Reserve page is behind a bot challenge (phase 0 spike, 2026-12-02). State banks are therefore out. "
         "Prediction 1 can't be tested; predictions 2–5 are scored on OCC + OTS below (the OCC data had been explored "
         "before they were written, the OTS data had not).",
         f"- Universe: banks whose charter class is national bank, federal savings bank or savings association "
         f"({j['supervised_certs']:,} certs, latest class; {j['actions_outside_universe']} matched actions belong to banks that later changed class).",
         f"- Study rows: {u['bank_quarters']:,} labeled bank-quarters of OCC- or OTS-supervised banks, "
         f"{u['failing_bank_quarters']} followed by a failure within a year ({u['failed_banks']} failed banks).",
         f"- An action counts only after its public date (issue + {r['settings']['public_lag_days']} days) and until its termination is public.",
         "", "## Predictions vs results", "", "| # | Prediction (docs/ENFORCEMENT_SCOPE.md) | Result | Held? |", "|---|---|---|---|",
         *[f"| {x['n']} | {x['prediction']} | {x['result']} | {'—' if x['held'] is None else ('yes' if x['held'] else '**no**')} |"
           for x in r["predictions"]],
         "", "## 1. Failure rate by open order", "",
         "| Strongest open order | Bank-quarters | Failed within a year |", "|---|---|---|",
         *[f"| {k} | {v['bank_quarters']:,} | {_pct(v['fail_rate'], 2)} |" for k, v in u["by_level"].items()],
         "",
         f"Under any order: {_pct(u['under_order']['share'])} of bank-quarters, failure rate {_pct(u['under_order']['fail_rate'], 2)} vs "
         f"{_pct(u['under_order']['fail_rate_not'], 3)} ({u['under_order']['lift']}× the base rate). "
         f"{_pct(u['under_order']['failing_bq_under_order'], 0)} of failing bank-quarters were under an order; "
         f"{u['failed_banks_under_order_in_final_year'][0]} of {u['failed_banks_under_order_in_final_year'][1]} failed banks were under one in their final year. "
         f"Escalated in the last 2 years: {_pct(u['escalated_2y']['fail_rate'], 2)}. An order terminated in the last 2 years: "
         f"{_pct(u['resolved_2y']['fail_rate'], 2)}.",
         "", "## 2. As a model feature (walk-forward 2005–2022, supervised banks)", "",
         "| Era | Model AUC | + enforcement AUC | Model top-1% recall | + enforcement top-1% recall |", "|---|---|---|---|---|",
         *[f"| {k} | {ft['model'][k].get('roc_auc')} | {ft['model_plus_enforcement'][k].get('roc_auc')} | "
           f"{ft['model'][k].get('recall_top1pct')} | {ft['model_plus_enforcement'][k].get('recall_top1pct')} |" for k in ["pooled", *ERAS]],
         "",
         f"Keep rule (top-1% recall +0.03 in both 2008–12 and 2013–22): **{'met' if ft['keep_rule_met'] else 'not met'}** "
         f"(Δ {ft['delta_recall_top1pct']['2008-12']:+.3f} and {ft['delta_recall_top1pct']['2013-22']:+.3f}).",
         "", "## 3. As a separate flag beside the tier", "",
         "High+ = the dashboard's risk score ≥ 95 (top 5% of all banks in the quarter, walk-forward).", "",
         "| Era | High+ flags | High+ catches | High+ OR under order flags | ...catches | Caught only by the order |", "|---|---|---|---|---|---|",
         *[f"| {k} | {_pct(v['high_flag_rate'])} | {_pct(v['high_recall'], 0)} | {_pct(v['screen_flag_rate'])} | {_pct(v['screen_recall'], 0)} | "
           f"{v['order_only_catches']} of {v['failing_bank_quarters']} |" for k, v in sc.items()],
         "", "## 4. Which came first: the order or the High+ tier?", "",
         "Failed supervised banks, looking at the 3 years before failure.", "",
         "| Failures | Banks | Had an order | Reached High+ | Neither | Order came first | Median days order before High+ | Median lead: order | Median lead: High+ |",
         "|---|---|---|---|---|---|---|---|---|",
         *[f"| {k} | {v['failed_banks']} | {v['with_order']} | {v['with_high']} | {v['neither']} | {_pct(v['order_first_share'], 0)} | "
           f"{v['median_days_order_before_high']} | {v['median_lead_days_order']} | {v['median_lead_days_high']} |" for k, v in lt.items()],
         "", "## 5. How orders end (resolving vs deteriorating)", "",
         f"- OCC orders issued 2001–2021: {oc['occ_orders_2001_21']:,}. Terminated: {oc['terminated']:,} (median "
         f"{oc['years_to_termination_median']} years, IQR {oc['years_to_termination_iqr'][0]}–{oc['years_to_termination_iqr'][1]}). "
         f"Ended in the bank's failure: {oc['ended_in_failure']} (median {oc['years_order_to_failure_median']} years after the order). "
         "Some terminations follow a merger rather than a recovery.",
         f"- Banks with orders (OCC + OTS): {oc['banks_with_orders']:,}. Escalated to a stronger order: {oc['escalated_banks']}, of which "
         f"{_pct(oc['fail_rate_escalated'], 0)} failed vs {_pct(oc['fail_rate_not_escalated'], 0)} of the rest.",
         f"- Received a PCA or capital directive: {oc['banks_with_pca_or_capital_directive']}, of which {_pct(oc['fail_rate_pca_or_capital_directive'], 0)} failed.",
         "", "## 6. Sensitivity", "",
         "| Variant | Under-order fail rate | Lift | Screen flags | Screen catches |", "|---|---|---|---|---|",
         *[f"| {k} | {_pct(v['univariate']['fail_rate'], 2)} | {v['univariate']['lift']}× | {_pct(v['screen_pooled']['screen_flag_rate'])} | "
           f"{_pct(v['screen_pooled']['screen_recall'], 0)} |" for k, v in r["sensitivity"].items()],
         "", "(Variants: public lag 30 / 60 / 90 days; 60 days without compliance-only OCC actions such as BSA or consumer.)",
         "", "## 7. Forward check (frozen end-2023 risk score, reports 2023Q4–2025Q3)", "",
         f"Supervised banks, {fw['bank_quarters']:,} bank-quarters, {fw['failing_bank_quarters']} followed by a failure within a year "
         f"(outcomes as of {fw['outcomes_asof']}). High+ flags {_pct(fw['high_flag_rate'])} and catches {_pct(fw['high_recall'], 0)}; "
         f"High+ OR under order flags {_pct(fw['screen_flag_rate'])} and catches {_pct(fw['screen_recall'], 0)}. "
         f"Bank-quarters under an order failed within a year at {_pct(fw['under_order_fail_rate'], 2)}.", "",
         "| Failed bank (OCC/OTS-supervised) | Failed | First public order | Strongest order | Best tier 2023Q4–2025Q3 |", "|---|---|---|---|---|",
         *[f"| {b['bank']} | {b['failed']} | {b['first_public_order'] or '—'} | {b['strongest_order'] or '—'} | {b['best_tier_in_window'] or '—'} |"
           for b in fw["failed_banks"]],
         "", "United Fidelity Bank, fsb motivated this study, so it is shown as a case and not counted as a success.",
         "", "## 8. Case: United Fidelity Bank, fsb against its order's minimums", "",
         f"{r['united_fidelity']['order']}. Minimums from the order: leverage ≥ 9%, total capital ≥ 12%; brokered deposits restricted.", "",
         "| Report | Leverage % | Total capital % | Brokered % of deposits | Multifamily / capital | Nonaccrual % of loans | Equity $M |",
         "|---|---|---|---|---|---|---|",
         *[f"| {x['report']} | {x['leverage_pct']} | {x['total_capital_pct'] if x['total_capital_pct'] is not None else '—'} | {x['brokered_pct_deposits']} | "
           f"{x['multifamily_to_capital']} | {x['nonaccrual_pct_loans']} | {x['equity_m']} |" for x in r["united_fidelity"]["rows"]],
         "", "Every public measure the order set moved the right way until the 2026 Q3 report. Earnings (negative net interest "
         "margin, negative ROA) did not, so the added capital did not come from profits. A tracker built on public data "
         "would have shown capital and funding improving and earnings not.",
         "", "Only failed banks are named. Banks under orders that did not fail appear in totals only (docs/SCOPE.md)."]
    (REPORTS / "ENFORCEMENT.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "fetch":
        fetch()
    elif cmd == "markdown":
        write_markdown(json.loads((REPORTS / "enforcement.json").read_text()))
    else:
        r = run()
        print(json.dumps({k: r[k] for k in ["join", "univariate", "screen_test"]}, indent=1, default=str))
