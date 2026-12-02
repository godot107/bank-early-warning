"""Forward test addendum: closings AFTER the pre-registered outcome cutoff (FORWARD_OUTCOME_ASOF).

The pre-registered forward test (src/forward.py, docs/FORWARD_TEST.md) stays exactly as run. This script scores
later closings with the SAME frozen model, on every report public before the bank failed, including reports after
FORWARD_LAST_REPORT (their outcome windows are still open, so no AUC or tier recall is computed from them).

    python src/forward_post.py fetch    # reports after FORWARD_LAST_REPORT + today's FDIC failed bank list -> data/raw/forward_post
    python src/forward_post.py run      # -> reports/forward_post.json + reports/FORWARD_POST.md (named failed banks only)

Publication rule (docs/SCOPE.md): only banks on the FDIC failed bank list leave this script. Ranks are computed
against all banks in the quarter, but no other bank's row, name or CERT is written anywhere.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from panel import add_features, load_financials  # noqa: E402
from sources import (FIELDS, FORWARD_FIRST_REPORT, FORWARD_LAST_REPORT, FORWARD_OUTCOME_ASOF, FORWARD_RAW,  # noqa: E402
                     PROCESSED, RAW, REPORT_LAG_DAYS, REPORTS, URLS, quarters)

POST_RAW = RAW / "forward_post"
BANKLIST_URL = "https://www.fdic.gov/bank-failures/download-data.csv"
UA = {"User-Agent": "bank-early-warning research (contact@willieman.com)"}
LAG_QUARTERS = 13
LOAN_MIX = {"LNREMULT": "Multifamily (5+ units)", "LNRENRES": "Commercial real estate (nonresidential)",
            "LNRERES": "1-4 family residential", "LNRECONS": "Construction & land", "LNCI": "Commercial & industrial",
            "LNCON": "Consumer"}


def fetch(force: bool = False) -> None:
    from fetch import _paged
    last = date.today()
    for q in [q for q in quarters(date(FORWARD_LAST_REPORT.year, 1, 1), last) if q > FORWARD_LAST_REPORT]:
        if pd.Timestamp(q) + pd.Timedelta(days=REPORT_LAG_DAYS) > pd.Timestamp(last):
            break                                   # not public yet
        out = POST_RAW / "financials" / f"{q:%Y%m%d}.parquet"
        if out.exists() and not force:
            continue
        df = _paged(URLS["financials"], f"REPDTE:{q:%Y%m%d}", ",".join(FIELDS), "CERT")
        if df.empty:
            print(f"{q}: not in the API yet, stopping")
            break
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(out, index=False)
        print(f"{q}: {len(df):,} banks", flush=True)
    r = requests.get(BANKLIST_URL, headers=UA, timeout=60)
    r.raise_for_status()
    POST_RAW.mkdir(parents=True, exist_ok=True)
    (POST_RAW / "banklist.csv").write_bytes(r.content)
    (POST_RAW / "banklist_asof.txt").write_text(f"{date.today()}\n")


def post_failures() -> pd.DataFrame:
    b = pd.read_csv(POST_RAW / "banklist.csv", encoding="cp1252")
    b.columns = [c.replace("\xa0", " ").strip() for c in b.columns]
    b["FAILDATE"] = pd.to_datetime(b["Closing Date"], format="mixed")
    b = b[b["FAILDATE"] > pd.Timestamp(FORWARD_OUTCOME_ASOF)]
    return pd.DataFrame({"CERT": b["Cert"].astype(int), "NAME": b["Bank Name"], "CITY": b["City"],
                         "STATE": b["State"], "FAILDATE": b["FAILDATE"]}).reset_index(drop=True)


def scored_panel() -> pd.DataFrame:
    """All banks, every report from 2023 Q4 to the latest fetched, scored with the frozen forward-test model."""
    import forward
    import score
    study_fin = load_financials()
    hist = study_fin[study_fin["REPDTE"] > pd.Timestamp(FORWARD_FIRST_REPORT) - pd.DateOffset(months=3 * LAG_QUARTERS)]
    fin = pd.concat([hist, load_financials(FORWARD_RAW), load_financials(POST_RAW)], ignore_index=True)
    fin = fin.drop_duplicates(["CERT", "REPDTE"]).sort_values(["CERT", "REPDTE"]).reset_index(drop=True)
    p = add_features(fin)
    raw = fin[["CERT", "REPDTE", "LNLSGR", *LOAN_MIX]].rename(columns=lambda c: c if c in ("CERT", "REPDTE") else f"raw_{c}")
    p = p.drop(columns=[c for c in ["LNLSGR", *LOAN_MIX] if c in p.columns]).merge(raw, on=["CERT", "REPDTE"], how="left")
    p = p[p["REPDTE"] >= pd.Timestamp(FORWARD_FIRST_REPORT)].reset_index(drop=True)
    p["available"] = p["REPDTE"] + pd.Timedelta(days=REPORT_LAG_DAYS)
    study = pd.read_parquet(PROCESSED / "panel.parquet")
    feats, m, *_ = forward.frozen_model(study)
    platt, lo, hi, *_ = forward.frozen_calibration(study)
    # Per-feature contribution to the log-odds (standardized value x coefficient), as a difference from the median
    # bank in the same quarter. Missing-value indicator terms are left out (they are near zero for full reports).
    imp, sc, lr = (step for _, step in m.steps)
    z = sc.transform(imp.transform(p[feats]))[:, :len(feats)] * lr.coef_[0][:len(feats)]
    contrib = pd.DataFrame(z, columns=[f"contrib_{f}" for f in feats], index=p.index)
    p = pd.concat([p, contrib - contrib.groupby(p["REPDTE"]).transform("median")], axis=1)
    p.attrs["features"] = list(feats)
    p["credit_prob"] = m.predict_proba(p[feats])[:, 1]
    p["logodds"] = m.decision_function(p[feats])
    p["pd_1y"] = platt.predict_proba(p[["logodds"]].clip(lo, hi))[:, 1]
    score.risk_columns(p)
    p["banks_in_quarter"] = p.groupby("REPDTE")["CERT"].transform("size")
    return p


# Peer percentiles shown per report (100 = highest value among all banks that quarter).
PEER_FEATURES = ("equity_ratio", "npl_ratio", "texas_ratio", "roa", "nim", "cost_of_funds",
                 "brokered_share", "cre_to_capital", "uninsured_share", "asset_growth_3y")


CONTRIB_SHOW = 0.3


def run() -> dict:
    fails = post_failures()
    p = scored_panel()
    res = {"outcome_cutoff": str(FORWARD_OUTCOME_ASOF),
           "banklist_asof": (POST_RAW / "banklist_asof.txt").read_text().strip(),
           "last_report_scored": f"{p['REPDTE'].max():%Y-%m-%d}", "banks": []}
    for _, f in fails.iterrows():
        rows = p[(p["CERT"] == f["CERT"]) & (p["available"] < f["FAILDATE"])].sort_values("REPDTE")
        b = {"bank": f"{f['NAME']} ({f['CITY']}, {f['STATE']})", "failed": f"{f['FAILDATE']:%Y-%m-%d}", "reports": []}
        for _, r in rows.iterrows():
            q = p[p["REPDTE"] == r["REPDTE"]]
            b["reports"].append({
                "report": f"{r['REPDTE']:%Y-%m-%d}", "public": f"{r['available']:%Y-%m-%d}",
                "in_preregistered_window": bool(r["REPDTE"] <= pd.Timestamp(FORWARD_LAST_REPORT)),
                "within_1y_of_failure": bool(f["FAILDATE"] <= r["available"] + pd.Timedelta(days=365)),
                "assets_m": round(float(r["ASSET"]) / 1000, 1), "risk_score": float(r["risk_score"]), "tier": r["tier"],
                "rank": int(r["rank_in_quarter"]), "of": int(r["banks_in_quarter"]), "lens": r["lens"],
                "credit_pct": round(float(r["credit_pct"]), 1), "rate_pct": round(float(r["rate_pct"]), 1),
                "pd_1y": round(float(r["pd_1y"]), 5), "pd_1y_all_banks_mean": round(float(q["pd_1y"].mean()), 5),
                "peer_percentile": {k: round(100 * float((q[k] < r[k]).mean()), 1) for k in PEER_FEATURES},
                "logodds_vs_median_by_feature": {f: round(float(r[f"contrib_{f}"]), 2) for f in p.attrs["features"]}})
        if len(rows):
            last = rows.iloc[-1]
            gross = float(pd.to_numeric(last["raw_LNLSGR"], errors="coerce"))
            b["loan_mix_last_report"] = {lab: round(100 * float(pd.to_numeric(last[f"raw_{c}"], errors="coerce")) / gross, 1)
                                         for c, lab in LOAN_MIX.items()
                                         if gross > 0 and pd.notna(pd.to_numeric(last[f"raw_{c}"], errors="coerce"))}
            b["best_tier"] = rows.loc[rows["risk_score"].idxmax(), "tier"]
        res["banks"].append(b)
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "forward_post.json").write_text(json.dumps(res, indent=2, default=str))
    write_markdown(res)
    return res


def write_markdown(r: dict) -> None:
    L = ["# Forward test addendum: closings after the outcome cutoff", "",
         f"The pre-registered forward test ([FORWARD.md](FORWARD.md)) counted failures through {r['outcome_cutoff']}. "
         f"Banks below closed later (FDIC failed bank list as of {r['banklist_asof']}). They are scored with the same "
         "frozen end-2023 model, on every report public before the closing, through the latest report fetched "
         f"({r['last_report_scored']}). Reports after 2025-09-30 are outside the pre-registered window, and their outcome "
         "windows are still open, so they add no AUC, recall or calibration numbers. This is a case study, not a result.", ""]
    for b in r["banks"]:
        L += [f"## {b['bank']}, closed {b['failed']}", ""]
        if not b["reports"]:
            L += ["No report scored before the closing.", ""]
            continue
        L += ["| Report | Public | Assets $M | Score | Tier | Rank | Lens | Credit pct | Rate pct | 1-yr PD | All banks' mean PD | Note |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for x in b["reports"]:
            note = "pre-registered window" if x["in_preregistered_window"] else "after window"
            if x["within_1y_of_failure"]:
                note += ", failure within 1 year"
            L.append(f"| {x['report']} | {x['public']} | {x['assets_m']:,} | {x['risk_score']} | {x['tier']} | "
                     f"#{x['rank']:,} of {x['of']:,} | {x['lens']} | {x['credit_pct']} | {x['rate_pct']} | {x['pd_1y']:.2%} | {x['pd_1y_all_banks_mean']:.2%} | {note} |")
        L += ["", f"Best tier: **{b['best_tier']}**.", "",
              "Loan mix in the last report before the closing (% of gross loans): " +
              ", ".join(f"{k} {v}%" for k, v in sorted(b["loan_mix_last_report"].items(), key=lambda kv: -kv[1])) + ".", "",
              "Percentile against all banks in the same quarter (100 = highest value; for roa, nim and equity_ratio a low "
              "percentile is the risky side):", "",
              "| Report | " + " | ".join(PEER_FEATURES) + " |", "|---|" + "---|" * len(PEER_FEATURES)]
        L += [f"| {x['report']} | " + " | ".join(str(x["peer_percentile"][k]) for k in PEER_FEATURES) + " |"
              for x in b["reports"]]
        c = pd.DataFrame({x["report"]: x["logodds_vs_median_by_feature"] for x in b["reports"]})
        c = c[c.abs().max(axis=1) >= CONTRIB_SHOW]
        c = c.loc[c[c.columns[-2 if len(c.columns) > 1 else -1]].sort_values().index]
        L += ["", "What moved the frozen model's score: each input's contribution to the log-odds, as a difference "
              "from the median bank that quarter (positive = riskier). Inputs with |contribution| >= "
              f"{CONTRIB_SHOW} in some report:", "",
              "| Input | " + " | ".join(c.columns) + " |", "|---|" + "---|" * len(c.columns)]
        L += [f"| {f} | " + " | ".join(f"{v:+.2f}" for v in row) + " |" for f, row in c.iterrows()]
        L += [""]
    L += ["Only banks on the FDIC failed bank list are named here (docs/SCOPE.md)."]
    (REPORTS / "FORWARD_POST.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "fetch":
        fetch("--force" in sys.argv)
    else:
        print(json.dumps(run(), indent=1, default=str))
