"""Forward test (pre-registered in docs/FORWARD_TEST.md): the model frozen at the end of 2023, scored on reports
first public in 2024+ and checked against failures through FORWARD_OUTCOME_ASOF.

    python src/forward.py fetch     # 2024Q1.. FORWARD_LAST_REPORT financials + current failures -> data/raw/forward
    python src/forward.py run       # -> reports/forward.json + reports/FORWARD.md (aggregates + failed banks only)

Frozen: features, logistic settings (train.logit), risk score / tiers (score.risk_columns), calibration variant
(pd_recent: Platt on the model's own out-of-sample record with outcomes resolved in the 3 years before 2024).
The model is fit ONCE on study rows whose outcome window closed by 2023-12-31. Survivors never leave this script
as rows: no names, no pseudonyms, no CERTs (docs/SCOPE.md).
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))
from panel import ALL_FEATURES, add_features, add_labels, load_financials  # noqa: E402
from sources import (FAILURE_RESTYPE, FIELDS, FORWARD_FIRST_REPORT, FORWARD_LAST_REPORT,  # noqa: E402
                     FORWARD_OUTCOME_ASOF, FORWARD_RAW, LAST_OUTCOME_DATE, PROCESSED, RAW, REPORTS, URLS, quarters)

STUDY_END = pd.Timestamp(LAST_OUTCOME_DATE)          # the model knows only outcomes resolved by this date
CALIB_YEARS = 3                                      # = score.CALIB_RECENT_YEARS (pd_recent, the dashboard's choice)
LAG_QUARTERS = 13                                    # history needed for 3-year growth features


def fetch(force: bool = False) -> None:
    from fetch import _paged
    qs = quarters(date(2024, 3, 31), FORWARD_LAST_REPORT)
    for q in qs:
        out = FORWARD_RAW / "financials" / f"{q:%Y%m%d}.parquet"
        if out.exists() and not force:
            continue
        df = _paged(URLS["financials"], f"REPDTE:{q:%Y%m%d}", ",".join(FIELDS), "CERT")
        missing = set(FIELDS) - set(df.columns)
        if missing:
            raise RuntimeError(f"{q}: API did not return {sorted(missing)}")
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(out, index=False)
        print(f"{q}: {len(df):,} banks", flush=True)
    fields = "CERT,NAME,CITYST,FAILDATE,FAILYR,RESTYPE,RESTYPE1,QBFASSET,QBFDEP,COST,CHCLASS1"
    f = _paged(URLS["failures"], f"FAILYR:[2001 TO {FORWARD_OUTCOME_ASOF.year}]", fields, "FAILDATE")
    f["FAILDATE"] = pd.to_datetime(f["FAILDATE"], format="%m/%d/%Y")
    f = f[f["FAILDATE"] <= pd.Timestamp(FORWARD_OUTCOME_ASOF)]
    f.to_parquet(FORWARD_RAW / "failures.parquet", index=False)
    print(f"failures 2024+: {int(((f['FAILDATE'].dt.year >= 2024) & (f['RESTYPE'] == FAILURE_RESTYPE)).sum())}")


BANKLIST = RAW / "fdic_list" / "banklist.csv"   # the FDIC's published failed bank list (updated at each closing)
DEVIATIONS: list[str] = []


def forward_failures() -> pd.DataFrame:
    """API failures table + any closing on the FDIC's published list after the API's last date (the API lags the
    list by weeks to months). Without this, a recent failure would be scored as a survivor."""
    f = pd.read_parquet(FORWARD_RAW / "failures.parquet")
    f = f[(f["RESTYPE"] == FAILURE_RESTYPE) & (f["FAILDATE"] <= pd.Timestamp(FORWARD_OUTCOME_ASOF))]
    f = f.sort_values("FAILDATE").drop_duplicates("CERT")[["CERT", "NAME", "CITYST", "FAILDATE", "QBFASSET", "COST"]]
    b = pd.read_csv(BANKLIST, encoding="cp1252")
    b.columns = [c.replace("\xa0", " ").strip() for c in b.columns]
    b["FAILDATE"] = pd.to_datetime(b["Closing Date"], format="mixed")
    api_last = f["FAILDATE"].max()
    extra = b[(b["FAILDATE"] > api_last) & (b["FAILDATE"] <= pd.Timestamp(FORWARD_OUTCOME_ASOF)) & ~b["Cert"].isin(f["CERT"])]
    if len(extra):
        DEVIATIONS[:] = [f"The FDIC API failures table ends {api_last:%Y-%m-%d}. {len(extra)} later closing(s) were taken from the "
                         f"FDIC's published failed bank list: " + ", ".join(f"{r['Bank Name']} ({r['FAILDATE']:%Y-%m-%d})"
                                                                            for _, r in extra.iterrows()) +
                         ". Their assets and cost come from the bank's last report, not the FDIC's estimate (not yet published in the API)."]
        f = pd.concat([f, pd.DataFrame({"CERT": extra["Cert"].astype(int), "NAME": extra["Bank Name"],
                                        "CITYST": extra["City"].str.upper() + ", " + extra["State"],
                                        "FAILDATE": extra["FAILDATE"], "QBFASSET": np.nan, "COST": np.nan})], ignore_index=True)
    return f


def test_panel() -> pd.DataFrame:
    """Features over study + forward quarters (growth needs lags), labels against today's failures list."""
    study = load_financials()
    hist = study[study["REPDTE"] > pd.Timestamp(FORWARD_FIRST_REPORT) - pd.DateOffset(months=3 * LAG_QUARTERS)]
    new = load_financials(FORWARD_RAW)
    fin = pd.concat([hist, new], ignore_index=True).sort_values(["CERT", "REPDTE"]).reset_index(drop=True)
    p = add_labels(add_features(fin), forward_failures(), last_outcome=FORWARD_OUTCOME_ASOF)
    p = p[(p["REPDTE"] >= pd.Timestamp(FORWARD_FIRST_REPORT)) & (p["REPDTE"] <= pd.Timestamp(FORWARD_LAST_REPORT))]
    assert p["labeled"].all(), "a forward report's outcome window is still open"
    assert p["available"].min() >= pd.Timestamp("2024-01-01")
    return p.reset_index(drop=True)


def frozen_model(study: pd.DataFrame):
    from train import logit
    train = study[study["labeled"] & (study["window_end"] <= STUDY_END)]
    feats, m = logit(ALL_FEATURES)
    m.fit(train[feats], train["y"])
    return feats, m, len(train), int(train["y"].sum())


def frozen_calibration(study: pd.DataFrame):
    """pd_recent as of 2024-01-01: Platt on walk-forward out-of-sample log-odds whose outcomes resolved in
    (2021-01-01, 2023-12-31]. Reuses score.walk_forward_scores (same code as the dashboard)."""
    import score
    cache = PROCESSED / "forward_walk_forward_logodds.parquet"   # deterministic replay of the dashboard's walk-forward
    if cache.exists():
        wf = pd.read_parquet(cache)
    else:
        wf = score.walk_forward_scores(study[study["REPDTE"] <= score.LAST])[["logodds"]]
        wf.to_parquet(cache)
    h = wf[["logodds"]].join(study[["y", "window_end"]])
    h = h[(h["window_end"] <= STUDY_END) & (h["window_end"] > STUDY_END - pd.DateOffset(years=CALIB_YEARS))]
    platt = LogisticRegression(C=1e6, max_iter=1000).fit(h[["logodds"]], h["y"])
    return platt, float(h["logodds"].min()), float(h["logodds"].max()), len(h), int(h["y"].sum())


def run() -> dict:
    import score
    study = pd.read_parquet(PROCESSED / "panel.parquet")
    test = test_panel()
    feats, m, n_train, n_train_pos = frozen_model(study)
    platt, lo, hi, n_cal, n_cal_pos = frozen_calibration(study)
    test["credit_prob"] = m.predict_proba(test[feats])[:, 1]
    test["logodds"] = m.decision_function(test[feats])
    test["pd_1y"] = platt.predict_proba(test[["logodds"]].clip(lo, hi))[:, 1]
    score.risk_columns(test)

    y = test["y"]
    res = {"setup": {"reports": f"{test['REPDTE'].min():%Y-%m-%d}..{test['REPDTE'].max():%Y-%m-%d}",
                     "quarters": int(test["REPDTE"].nunique()), "bank_quarters": len(test),
                     "outcome_asof": str(FORWARD_OUTCOME_ASOF), "train_rows": n_train, "train_failures": n_train_pos,
                     "calibration_rows": n_cal, "calibration_failures": n_cal_pos, "failing_bank_quarters": int(y.sum())},
           "auc": {}, "tiers": {}, "calibration": {}, "failed_banks": [], "deviations": DEVIATIONS}
    for c in ("risk_score", "credit_pct", "rate_pct"):
        res["auc"][c] = round(float(roc_auc_score(y, test[c])), 3) if 0 < y.sum() < len(y) else None
    # bank-level bootstrap interval for the headline AUC (resample banks, not rows)
    rng = np.random.default_rng(7)
    certs = test["CERT"].unique()
    pos_certs = test.loc[y == 1, "CERT"].unique()
    neg_certs = np.setdiff1d(certs, pos_certs)
    g = test.groupby("CERT").indices
    boots = []
    for _ in range(500):
        pick = np.concatenate([rng.choice(pos_certs, len(pos_certs)), rng.choice(neg_certs, len(neg_certs))])
        idx = np.concatenate([g[c] for c in pick])
        boots.append(roc_auc_score(y.values[idx], test["risk_score"].values[idx]))
    res["auc"]["risk_score_95ci_by_bank"] = [round(float(np.percentile(boots, 2.5)), 3), round(float(np.percentile(boots, 97.5)), 3)]
    for name, cut in {"critical_top1pct": 99, "high_top5pct": 95, "elevated_top20pct": 80}.items():
        sel = test["risk_score"] >= cut
        res["tiers"][name] = {"bank_quarters": int(sel.sum()), "failed_within_1y": int((sel & (y == 1)).sum()),
                              "recall": round(float(sel[y == 1].mean()), 3) if y.sum() else None}
    by = test.groupby(test["REPDTE"].dt.year)
    res["calibration"] = {"by_report_year": {int(k): {"expected": round(float(v["pd_1y"].sum()), 1), "observed": int(v["y"].sum())}
                                             for k, v in by},
                          "total": {"expected": round(float(test["pd_1y"].sum()), 1), "observed": int(y.sum()),
                                    "brier": round(float(brier_score_loss(y, test["pd_1y"])), 6),
                                    "brier_base_rate": round(float(brier_score_loss(y, np.full(len(y), study.loc[study["labeled"], "y"].mean()))), 6)}}

    # failed banks (named): every forward report before failure, best rank, first High+ report and its lead time
    fails = forward_failures()
    fails = fails[fails["FAILDATE"] > pd.Timestamp("2024-01-01")]
    for _, f in fails.iterrows():
        rows = test[test["CERT"] == f["CERT"]].sort_values("REPDTE")
        rows = rows[rows["available"] < f["FAILDATE"]]
        assets = f["QBFASSET"] if pd.notna(f["QBFASSET"]) else (float(rows["ASSET"].iloc[-1]) if len(rows) else np.nan)
        b = {"bank": f"{str(f['NAME']).title()} ({f['CITYST']})", "failed": f"{f['FAILDATE']:%Y-%m-%d}",
             "assets_m": round(float(assets) / 1000, 1) if pd.notna(assets) else None,
             "fdic_cost_m": round(float(f["COST"]) / 1000, 1) if pd.notna(f["COST"]) else None,
             "reports_scored": len(rows)}
        if len(rows):
            best = rows.loc[rows["risk_score"].idxmax()]
            high = rows[rows["risk_score"] >= 95]
            last = rows.iloc[-1]
            b.update({"best_score": float(best["risk_score"]), "best_tier": best["tier"], "best_rank": int(best["rank_in_quarter"]),
                      "best_lens": best["lens"], "best_report": f"{best['REPDTE']:%Y-%m-%d}",
                      "last_report": f"{last['REPDTE']:%Y-%m-%d}", "last_score": float(last["risk_score"]),
                      "last_tier": last["tier"], "last_lens": last["lens"], "last_pd_1y": round(float(last["pd_1y"]), 4),
                      "first_high_public": f"{high['available'].min():%Y-%m-%d}" if len(high) else None,
                      "lead_days_from_first_high": int((f["FAILDATE"] - high["available"].min()).days) if len(high) else None,
                      "banks_in_last_quarter": int((test["REPDTE"] == last["REPDTE"]).sum())})
        else:
            b["note"] = "no report scored before failure (failed before any 2024+ report was public, or no filing)"
        res["failed_banks"].append(b)

    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "forward.json").write_text(json.dumps(res, indent=2, default=str))
    write_markdown(res)
    return res


def scorecard(r: dict) -> list[str]:
    """The five predictions written before the run, checked mechanically from the results."""
    fb = [b for b in r["failed_banks"] if b.get("reports_scored")]
    high = [b for b in fb if b["best_score"] >= 95]
    rep = next((b for b in fb if b["bank"].startswith("Republic")), None)
    missed = [b["bank"].split(" (")[0] for b in fb if b["best_score"] < 95]
    exp, obs = r["calibration"]["total"]["expected"], r["calibration"]["total"]["observed"]
    rows = [("Risk score ROC AUC ≥ 0.85", f"{r['auc']['risk_score']} (95% CI {r['auc']['risk_score_95ci_by_bank'][0]}–"
             f"{r['auc']['risk_score_95ci_by_bank'][1]})", r["auc"]["risk_score"] >= 0.85),
            ("At least half of failed banks reach High (top 5%)", f"{len(high)} of {len(fb)}", len(high) >= len(fb) / 2),
            ("Republic First reaches High+ via the rates-and-run lens",
             f"{rep['best_tier']}, {rep['best_lens']}" if rep else "not scored",
             bool(rep) and rep["best_score"] >= 95 and rep["best_lens"] == "Rates & run"),
            ("Calibration over-predicts (expected ≥ 2× observed)", f"expected {exp} vs observed {obs}", exp >= 2 * obs),
            ("At least one failure missed (never above Elevated)", f"{len(missed)}: " + ", ".join(missed) if missed else "none",
             any(b["best_score"] < 95 for b in fb))]
    return [f"| {i} | {a} | {b} | {'yes' if ok else '**no**'} |" for i, (a, b, ok) in enumerate(rows, 1)]


def write_markdown(r: dict) -> None:
    s, a, t, c = r["setup"], r["auc"], r["tiers"], r["calibration"]
    L = ["# Forward test results", "",
         "Pre-registered in [docs/FORWARD_TEST.md](../docs/FORWARD_TEST.md). The model was frozen at the end of 2023 and "
         f"scored on {s['quarters']} report quarters ({s['reports']}, {s['bank_quarters']:,} bank-quarters). Outcomes are "
         f"as of {s['outcome_asof']}. {s['failing_bank_quarters']} bank-quarters were followed by a failure within a year.", "",
         "## Headline", "",
         f"- **ROC AUC (risk score): {a['risk_score']}**, with a 95% bank-bootstrap interval of {a['risk_score_95ci_by_bank'][0]}–"
         f"{a['risk_score_95ci_by_bank'][1]}. The credit lens alone scores {a['credit_pct']} and the rates-and-run lens {a['rate_pct']}.",
         *[f"- **{k.split('_')[0].title()} tier** ({k.split('_')[1].replace('top', 'top ').replace('pct', '%')}): "
           f"{v['bank_quarters']:,} bank-quarters, {v['failed_within_1y']} followed by a failure within a year (recall {v['recall']})."
           for k, v in t.items()],
         f"- **Calibration:** expected {c['total']['expected']} failing bank-quarters vs {c['total']['observed']} observed. "
         f"Brier score {c['total']['brier']} vs {c['total']['brier_base_rate']} for the base rate.", "",
         "## Pre-registered predictions vs results", "",
         "| # | Prediction (docs/FORWARD_TEST.md) | Result | Held? |", "|---|---|---|---|",
         *scorecard(r), "",
         "## Each failed bank", "",
         "Lead days count from the first report public in 2024 or later at High or above. A bank already High in the "
         "first forward report (public 2024-02-14) may have been flagged earlier in the study data, so its lead time is "
         "a lower bound.", "",
         "| Bank | Failed | Assets $M | Reports scored | Best (score, tier, rank, lens, report) | Last report before failure | First High+ public | Lead days |",
         "|---|---|---|---|---|---|---|---|"]
    for b in r["failed_banks"]:
        if b.get("reports_scored"):
            L.append(f"| {b['bank']} | {b['failed']} | {b['assets_m']} | {b['reports_scored']} | {b['best_score']}, {b['best_tier']}, "
                     f"#{b['best_rank']} of ~{b['banks_in_last_quarter']:,}, {b['best_lens']}, {b['best_report']} | "
                     f"{b['last_score']} {b['last_tier']} ({b['last_lens']}), PD {b['last_pd_1y']:.1%} | "
                     f"{b['first_high_public'] or '—'} | {b['lead_days_from_first_high'] if b['lead_days_from_first_high'] is not None else '—'} |")
        else:
            L.append(f"| {b['bank']} | {b['failed']} | {b['assets_m']} | 0 | {b['note']} | | | |")
    if r["deviations"]:
        L += ["", "## Deviations from the pre-registration", "", *[f"- {d}" for d in r["deviations"]]]
    post = REPORTS / "forward_post.json"
    if post.exists():   # closings after the outcome cutoff: logged here, never merged into the numbers above
        pr = json.loads(post.read_text())
        L += ["", "## Closings after the outcome cutoff (addendum, not in the results above)", "",
              f"These banks closed after {pr['outcome_cutoff']}, so the pre-registered run scored them as survivors. "
              "Every number above is unchanged. Details in [FORWARD_POST.md](FORWARD_POST.md).", ""]
        for b in pr["banks"]:
            pre = [x for x in b["reports"] if x["in_preregistered_window"]]
            after = [x for x in b["reports"] if not x["in_preregistered_window"]]
            best_pre = max(pre, key=lambda x: x["risk_score"]) if pre else None
            last = b["reports"][-1] if b["reports"] else None
            L.append(f"- **{b['bank']}**, closed {b['failed']}. " +
                     (f"Best in the pre-registered window: {best_pre['risk_score']}, {best_pre['tier']} "
                      f"(#{best_pre['rank']:,} of {best_pre['of']:,}, {best_pre['report']}); none of those reports had "
                      "the closing within its one-year window, so the AUC and recall above are unaffected. " if best_pre else "") +
                     (f"Last report before the closing ({last['report']}, public {last['public']}, {len(after)} report(s) after "
                      f"the window): {last['risk_score']}, {last['tier']} (#{last['rank']:,} of {last['of']:,}, {last['lens']})." if last else
                      "No report scored before the closing."))
    L += ["", "## By report year (calibration)", "", "| Report year | Expected | Observed |", "|---|---|---|",
          *[f"| {k} | {v['expected']} | {v['observed']} |" for k, v in c["by_report_year"].items()],
          "", "Banks that didn't fail appear only in these totals (docs/FORWARD_TEST.md, publication rule)."]
    (REPORTS / "FORWARD.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "fetch":
        fetch("--force" in sys.argv)
    elif cmd == "markdown":
        write_markdown(json.loads((REPORTS / "forward.json").read_text()))
    else:
        print(json.dumps(run(), indent=1, default=str))
