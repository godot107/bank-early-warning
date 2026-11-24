"""Walk-forward backtest + the 2023 case study + leaky contrasts.

    python src/train.py                # writes reports/results.json, reports/RESULTS.md, data/processed/scores.parquet

Model settings are FIXED here up front (no tuning on test years; docs/PLAN.md). Every number reported
comes from a model that only saw outcomes known before its prediction date.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from panel import ALL_FEATURES, CREDIT_FEATURES, failures_table  # noqa: E402
from sources import LAST_OUTCOME_DATE, PROCESSED, REPORTS  # noqa: E402
from split import group_split, random_split, time_split, walk_forward  # noqa: E402

SEED = 7
TOP_FRAC = 0.01            # "watch list" = riskiest 1% of banks in a quarter (~50-90 banks)
LEAD_FRAC = 0.05           # lead time = first quarter a failed bank entered the riskiest 5%
WF_YEARS = list(range(2005, 2023))
CRISIS = list(range(2008, 2013))


# ---------------------------------------------------------------- models
def logit(features):
    return features, make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler(),
                                   LogisticRegression(C=0.1, class_weight="balanced", max_iter=5000))


def hgb(features):
    return features, HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=300,
                                                    l2_regularization=1.0, class_weight="balanced",
                                                    random_state=SEED)


MODELS = {
    "logit_credit": lambda: logit(CREDIT_FEATURES),
    "logit_all": lambda: logit(ALL_FEATURES),
    "hgb_all": lambda: hgb(ALL_FEATURES),
}
# Rules need no training: a higher score = riskier.
RULES = {
    "rule_texas_ratio": lambda d: d["texas_ratio"],
    "rule_low_equity": lambda d: -d["equity_ratio"],
    # 2023 mechanism, written down before looking at 2023: hidden securities losses x runnable funding.
    "rule_rate_run": lambda d: d["unrealized_loss_equity"].clip(lower=0) * d["uninsured_share"],
}


def fit_predict(name, train, test):
    feats, m = MODELS[name]()
    m.fit(train[feats], train["y"])
    return m.predict_proba(test[feats])[:, 1], m


def score_all(train, test) -> pd.DataFrame:
    s = pd.DataFrame(index=test.index)
    for name in MODELS:
        s[name], _ = fit_predict(name, train, test)
    for name, f in RULES.items():
        s[name] = f(test).astype(float).fillna(-np.inf)
    return s


# ---------------------------------------------------------------- metrics
def quarter_pct_rank(score: pd.Series, repdte: pd.Series) -> pd.Series:
    """Percentile rank within each quarter (1.0 = riskiest bank that quarter)."""
    return score.groupby(repdte).rank(pct=True, method="average")


def metrics(y, score, repdte) -> dict:
    y = np.asarray(y)
    if y.sum() == 0 or y.sum() == len(y):
        return {"n": int(len(y)), "positives": int(y.sum())}
    s = pd.Series(np.asarray(score, float), index=repdte.index).replace(-np.inf, np.nan)
    s = s.fillna(s.min() - 1 if s.notna().any() else 0)
    pr = quarter_pct_rank(s, repdte)
    top = pr >= 1 - TOP_FRAC
    return {"n": int(len(y)), "positives": int(y.sum()),
            "roc_auc": round(float(roc_auc_score(y, s)), 4),
            "pr_auc": round(float(average_precision_score(y, s)), 4),
            "base_rate": round(float(y.mean()), 5),
            "recall_top1pct": round(float(top[y == 1].mean()), 4),
            "precision_top1pct": round(float(y[top.values].mean()) if top.any() else 0.0, 4)}


# ---------------------------------------------------------------- experiments
def run(panel: pd.DataFrame) -> dict:
    out = {"settings": {"top_frac": TOP_FRAC, "lead_frac": LEAD_FRAC, "seed": SEED,
                        "last_outcome": str(LAST_OUTCOME_DATE)}, "walk_forward": {}, "pooled": {}}
    scored = []
    for year, tr, te in walk_forward(panel, WF_YEARS):
        s = score_all(tr, te)
        s[["CERT", "REPDTE", "y", "FAILDATE"]] = te[["CERT", "REPDTE", "y", "FAILDATE"]]
        scored.append(s)
        out["walk_forward"][year] = {"train_rows": len(tr), "train_pos": int(tr["y"].sum()),
                                     **{k: metrics(te["y"], s[k], te["REPDTE"]) for k in [*MODELS, *RULES]}}
        print(year, {k: out["walk_forward"][year][k].get("roc_auc") for k in [*MODELS, *RULES]}, flush=True)
    sc = pd.concat(scored)
    names = [*MODELS, *RULES]
    for label, yrs in {"crisis_2008_2012": CRISIS, "quiet_2013_2021": list(range(2013, 2022)),
                       "all_2005_2022": WF_YEARS}.items():
        m = sc["REPDTE"].dt.year.isin(yrs)
        out["pooled"][label] = {k: metrics(sc.loc[m, "y"], sc.loc[m, k], sc.loc[m, "REPDTE"]) for k in names}

    out["case_2023"] = case_2023(panel)
    out["lead_time"] = lead_time(sc)
    out["leaky_contrast"] = leaky_contrast(panel)
    sc.to_parquet(PROCESSED / "scores.parquet")
    return out


def case_2023(panel: pd.DataFrame) -> dict:
    """Score the last reports before the 2023 failures (2022Q3 and 2022Q4) with a model trained only on
    outcomes known by 2022Q3's publication date. Outcome = failed after the report was public and by
    2023-12-31 (for 2022Q4 that window is ~10.5 months: noted as partial)."""
    rows = panel[panel["REPDTE"].isin(pd.to_datetime(["2022-09-30", "2022-12-31"]))].copy()
    rows["y"] = (rows["FAILDATE"].notna() & (rows["FAILDATE"] > rows["available"])
                 & (rows["FAILDATE"] <= pd.Timestamp(LAST_OUTCOME_DATE))).astype(int)
    cutoff = rows["available"].min()
    lab = panel[panel["labeled"]]
    train = lab[lab["window_end"] <= cutoff]
    s = score_all(train, rows)
    names = [*MODELS, *RULES]
    res = {"train_rows": len(train), "train_pos": int(train["y"].sum()), "quarters": {}}
    fails = failures_table().set_index("CERT")
    for q, g in rows.groupby("REPDTE"):
        gs = s.loc[g.index]
        res["quarters"][f"{q:%Y-%m-%d}"] = {k: metrics(g["y"], gs[k], g["REPDTE"]) for k in names}
        # Rank of each bank that went on to fail (named: failed banks are public record).
        ranks = {}
        for k in names:
            pr = gs[k].replace(-np.inf, np.nan).rank(pct=True)
            for idx in g.index[g["y"] == 1]:
                cert = int(g.at[idx, "CERT"])
                ranks.setdefault(fails.at[cert, "NAME"], {})[k] = {
                    "pct_rank": round(float(pr.at[idx]), 4),
                    "rank": int(gs[k].rank(ascending=False, method="min").at[idx]), "of": int(len(g))}
        res["quarters"][f"{q:%Y-%m-%d}"]["failed_bank_ranks"] = ranks
    return res


def lead_time(sc: pd.DataFrame, model: str = "logit_all") -> dict:
    """For banks that failed 2008-2012: how long before failure did they first enter the riskiest 5%
    (and stay flagged through failure)? Uses walk-forward scores only (no look-ahead)."""
    sc = sc.copy()
    sc["pr"] = quarter_pct_rank(sc[model], sc["REPDTE"])
    f = sc[sc["FAILDATE"].between("2008-01-01", "2012-12-31")].sort_values(["CERT", "REPDTE"])
    leads = []
    for cert, g in f.groupby("CERT"):
        flagged = (g["pr"] >= 1 - LEAD_FRAC).values
        if not flagged[-1]:
            leads.append(np.nan)    # not flagged at its last usable report = missed
            continue
        i = len(flagged) - 1
        while i > 0 and flagged[i - 1]:
            i -= 1
        leads.append((g["FAILDATE"].iloc[i] - g["REPDTE"].iloc[i]).days / 30.44)
    leads = pd.Series(leads)
    return {"model": model, "failed_banks": int(len(leads)), "flagged_at_last_report": int(leads.notna().sum()),
            "median_months_flagged_before_failure": round(float(leads.median()), 1),
            "p25_months": round(float(leads.quantile(.25)), 1), "p75_months": round(float(leads.quantile(.75)), 1)}


def leaky_contrast(panel: pd.DataFrame) -> dict:
    res = {}
    for label, (tr, te) in {"random_bank_quarter": random_split(panel), "grouped_by_bank": group_split(panel),
                            "time_crisis_2008_2012": time_split(panel, "2008-01-01", "2012-12-31")}.items():
        p, _ = fit_predict("hgb_all", tr, te)
        res[label] = metrics(te["y"], p, te["REPDTE"])
    return res


def write_markdown(r: dict) -> str:
    names = [*MODELS, *RULES]
    L = ["# Results", "", f"Generated by `src/train.py`. Outcome scope ends {r['settings']['last_outcome']}. "
         f"Watch list = riskiest {r['settings']['top_frac']:.0%} of banks each quarter.", ""]
    for label, block in r["pooled"].items():
        L += [f"## Walk-forward, {label}", "", "| model | ROC AUC | PR AUC | recall @ top 1% | precision @ top 1% | positives |",
              "|---|---|---|---|---|---|"]
        for k in names:
            m = block[k]
            L.append(f"| {k} | {m.get('roc_auc', '-')} | {m.get('pr_auc', '-')} | {m.get('recall_top1pct', '-')} | "
                     f"{m.get('precision_top1pct', '-')} | {m['positives']} |")
        L.append("")
    L += ["## 2023 case study (failed banks only are named)", ""]
    for q, block in r["case_2023"]["quarters"].items():
        L += [f"### Report date {q}", "", "| bank | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
        for bank, ranks in block["failed_bank_ranks"].items():
            L.append(f"| {bank} | " + " | ".join(f"#{ranks[k]['rank']} of {ranks[k]['of']}" for k in names) + " |")
        L.append("")
    lt = r["lead_time"]
    L += ["## Lead time (2008-2012 failures)", "",
          f"{lt['flagged_at_last_report']} of {lt['failed_banks']} failed banks were in the riskiest "
          f"{r['settings']['lead_frac']:.0%} at their last usable report ({lt['model']}); median "
          f"{lt['median_months_flagged_before_failure']} months of continuous warning "
          f"(IQR {lt['p25_months']}-{lt['p75_months']}).", "",
          "## Leaky contrast (hgb_all)", "", "| split | ROC AUC | PR AUC | recall @ top 1% |", "|---|---|---|---|"]
    for k, m in r["leaky_contrast"].items():
        L.append(f"| {k} | {m.get('roc_auc')} | {m.get('pr_auc')} | {m.get('recall_top1pct')} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    panel = pd.read_parquet(PROCESSED / "panel.parquet")
    r = run(panel)
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "results.json").write_text(json.dumps(r, indent=2, default=str))
    (REPORTS / "RESULTS.md").write_text(write_markdown(r))
    print((REPORTS / "RESULTS.md").read_text())
