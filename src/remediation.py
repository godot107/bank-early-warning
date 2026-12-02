"""Remediation playbook: what banks in the Critical tier actually did next, and how each path ended.

    python src/remediation.py      # -> reports/remediation.json + reports/REMEDIATION.md

The chat analyst's remediation plans come from the fixed, sourced catalog in src/kpis.py (supervisor step + bank
action per red flag); the model only arranges them. This script checks those steps against history: for each bank's
FIRST quarter in the Critical tier (2005-2021), it compares that report with the bank's report about a year later
(or its last report, if it failed or left the data sooner) and records which catalog steps show up in the numbers.

Then, per situation (the red flags tripped on entry), it lists each option with how often banks took it and how
banks that took it ended up, against banks in the same situation that didn't. This is descriptive history, not
causal: banks able to raise capital were often healthier to begin with.

Publication rule (docs/SCOPE.md): aggregates only. No bank name, pseudonym or CERT leaves this script.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kpis import FLAGS  # noqa: E402
from sources import PROCESSED, REPORTS  # noqa: E402

LAST_ENTRY = pd.Timestamp("2021-12-31")      # entries need a year of follow-up inside the 2022 Q4 data
FOLLOW_QUARTERS = 4
MIN_N = 20                                   # don't report a rate on fewer banks than this
OUTCOMES = ["Failed", "Merged or closed without failing", "Still open at end-2022"]

# Situations = red-flag families on the entry report (a bank can be in several). Ids are src/kpis.py flag ids.
SITUATIONS = {
    "Capital below a PCA line": ["pca_critical", "pca_under", "pca_sig_under", "pca_t1rbc_under", "pca_t1rbc_sig_under",
                                 "pca_total_rbc_under", "pca_total_rbc_sig_under", "pca_cet1_under", "pca_cet1_sig_under"],
    "Bad loans exceed capital + reserves": ["texas_ratio"],
    "High noncurrent loans": ["npl_high"],
    "Construction concentration": ["construction_conc"],
    "Commercial real estate concentration": ["cre_conc"],
    "Heavy brokered funding": ["brokered_heavy"],
    "Rate losses or runnable deposits": ["hidden_losses", "mv_capital_low", "uninsured_heavy", "thin_liquidity"],
    "Losing money": ["losing_money"],
}


def _options(e: pd.DataFrame) -> dict[str, tuple[pd.Series, pd.Series, str]]:
    """option -> (took it, eligible, catalog wording it checks). Measured entry report vs follow-up report."""
    every = pd.Series(True, index=e.index)
    return {
        "Raise capital (Tier 1 dollars up 5%+)":
            (e["tier1_m_1"] >= 1.05 * e["tier1_m"], every, "raise capital / recapitalize"),
        "Return to profit (ROA > 0 a year later)":
            (e["roa_1"] > 0, e["roa"] < 0, "cut costs, reprice loans and deposits"),
        "Shrink the balance sheet (assets down 5%+)":
            (e["assets_m_1"] <= 0.95 * e["assets_m"], every, "shrink the balance sheet"),
        "Cut construction loans (dollars down 25%+)":
            (e["loans_con_m_1"] <= 0.75 * e["loans_con_m"], e["construction_to_capital"] >= 1,
             "slow new construction lending"),
        "Cut commercial real estate loans (dollars down 10%+)":
            (e["loans_cre_m_1"] <= 0.90 * e["loans_cre_m"], e["cre_to_capital"] >= 3,
             "diversify, sell participations"),
        "Replace brokered deposits (share down 25%+)":
            (e["brokered_share_1"] <= 0.75 * e["brokered_share"], e["brokered_share"] >= 0.10,
             "replace hot money with core deposits"),
        "Build reserves (reserves / loans up)":
            (e["reserves_m_1"] / e["loans_m_1"] > e["reserves_m"] / e["loans_m"], every, "build reserves"),
    }


def episodes() -> pd.DataFrame:
    b = pd.read_parquet(PROCESSED / "bank_quarter.parquet")
    b["date"] = pd.to_datetime(b["report_date"])
    b = b.sort_values(["bank_key", "date"]).reset_index(drop=True)
    end, last = b["date"].max(), b.groupby("bank_key")["date"].max()
    e = b[b["tier"] == "Critical"].groupby("bank_key").head(1)
    e = e[e["date"] <= LAST_ENTRY].copy()
    failed = e["outcome"].str.startswith("Failed")
    e["outcome_group"] = np.where(failed, OUTCOMES[0], np.where(e["bank_key"].map(last) < end, OUTCOMES[1], OUTCOMES[2]))
    e["era"] = np.where(e["date"].dt.year <= 2012, "2005-12", "2013-21")
    fu = b.merge(e[["bank_key", "date"]].rename(columns={"date": "d0"}), on="bank_key")
    fu = fu[(fu["date"] > fu["d0"]) & (fu["date"] <= fu["d0"] + pd.offsets.QuarterEnd(FOLLOW_QUARTERS))]
    fu = fu.sort_values("date").groupby("bank_key").tail(1).set_index("bank_key")
    keep = ["date", "tier", "tier1_m", "roa", "assets_m", "loans_con_m", "loans_cre_m", "brokered_share", "reserves_m",
            "loans_m"]
    for c in keep:
        e[f"{c}_1"] = e["bank_key"].map(fu[c])
    e["follow_days"] = (e["date_1"] - e["date"]).dt.days
    fl = pd.read_parquet(PROCESSED / "flags.parquet")
    fl = fl[fl["bq"].isin(e["bq"])]
    for s, ids in SITUATIONS.items():
        e[s] = e["bq"].isin(fl.loc[fl["flag_id"].isin(ids), "bq"])
    return e.reset_index(drop=True)


def _rate(x: pd.Series) -> float | None:
    return round(float(x.mean()), 3) if len(x) >= MIN_N else None


def did_it_happen(e: pd.DataFrame) -> dict:
    f = e[e["date_1"].notna()]
    opts = _options(f)
    out = {}
    for name, (took, elig, _) in opts.items():
        out[name] = {g: {"n": int(elig[f["outcome_group"] == g].sum()),
                         "took": _rate(took[elig & (f["outcome_group"] == g)])} for g in OUTCOMES}
        out[name]["All"] = {"n": int(elig.sum()), "took": _rate(took[elig])}
    return out


def playbook(e: pd.DataFrame) -> dict:
    f = e[e["date_1"].notna()]
    opts = _options(f)
    book = {}
    for s, ids in SITUATIONS.items():
        ins = f[s]
        if ins.sum() < MIN_N:
            continue
        cat = [i for i in FLAGS if i["id"] in ids]
        entry = {"banks": int(ins.sum()),
                 "outcomes": {g: _rate(f.loc[ins, "outcome_group"] == g) for g in OUTCOMES},
                 "catalog_bank_actions": sorted({i["bank"] for i in cat}),
                 "options": {}}
        for name, (took, elig, wording) in opts.items():
            m = ins & elig
            if m.sum() < MIN_N:
                continue
            t, nt = f[m & took], f[m & ~took]
            entry["options"][name] = {
                "eligible": int(m.sum()), "took": _rate(took[m]), "catalog_wording": wording,
                "took_it": {"n": len(t), **{g: _rate(t["outcome_group"] == g) for g in OUTCOMES}},
                "did_not": {"n": len(nt), **{g: _rate(nt["outcome_group"] == g) for g in OUTCOMES}}}
        book[s] = entry
    return book


def supervisors(e_unused: pd.DataFrame | None = None) -> dict | None:
    """OCC/OTS only: was a public order already open, or issued within a year, when a bank entered Critical?"""
    try:
        import enforcement as en
        a, _ = en.actions()
        sp = en.study_panel(a)
    except Exception as exc:                       # enforcement raw data not fetched
        return {"skipped": f"enforcement data unavailable ({type(exc).__name__})"}
    sp = sp.sort_values(["CERT", "REPDTE"])
    c = sp[sp["tier"] == "Critical"].groupby("CERT").head(1)
    c = c[c["REPDTE"] <= LAST_ENTRY]
    m = c[["CERT", "available", "FAILDATE"]].merge(a[["CERT", "public", "term_public", "level"]], on="CERT", how="left")
    open_ = (m["public"] <= m["available"]) & (m["term_public"].isna() | (m["term_public"] > m["available"]))
    new = (m["public"] > m["available"]) & (m["public"] <= m["available"] + pd.Timedelta(days=365))
    g = m.assign(open_=open_, new=new).groupby("CERT").agg(open_=("open_", "any"), new=("new", "any"),
                                                           failed=("FAILDATE", lambda x: x.notna().any()))
    res = {"banks": len(g), "already_under_order": _rate(g["open_"]), "new_order_within_1y": _rate(g["new"]),
           "either": _rate(g["open_"] | g["new"])}
    for k, sub in [("failed", g[g["failed"]]), ("did_not_fail", g[~g["failed"]])]:
        res[k] = {"banks": len(sub), "already_under_order": _rate(sub["open_"]), "new_order_within_1y": _rate(sub["new"])}
    return res


# Raising capital and returning to profit are close to outcomes (a profitable, recapitalized bank rarely fails), so
# they are reported as recovery markers; the rest are actions a bank's management controls directly.
MARKERS = ("Raise capital (Tier 1 dollars up 5%+)", "Return to profit (ROA > 0 a year later)")


def in_brief(book: dict) -> list[dict]:
    """Per situation: the recovery marker and the controllable action whose takers failed least relative to
    non-takers, and steps that banks which failed took MORE often (usually forced). Only options rated on both sides."""
    out = []
    for sname, d in book.items():
        rows = [(n, x) for n, x in d["options"].items()
                if x["took_it"][OUTCOMES[0]] is not None and x["did_not"][OUTCOMES[0]] is not None]
        gap = lambda nx: nx[1]["did_not"][OUTCOMES[0]] - nx[1]["took_it"][OUTCOMES[0]]  # noqa: E731
        pick = lambda cand: max(cand, key=gap) if cand else None  # noqa: E731
        def show(nx):
            return None if nx is None or gap(nx) <= 0 else {
                "option": nx[0], "managed_it": nx[1]["took"], "failed_if_taken": nx[1]["took_it"][OUTCOMES[0]],
                "failed_if_not": nx[1]["did_not"][OUTCOMES[0]]}
        out.append({"situation": sname, "banks": d["banks"], "failed": d["outcomes"][OUTCOMES[0]],
                    "marker": show(pick([r for r in rows if r[0] in MARKERS])),
                    "action": show(pick([r for r in rows if r[0] not in MARKERS])),
                    "taken_more_by_failed_banks": [n for n, x in rows
                                                   if x["took_it"][OUTCOMES[0]] > x["did_not"][OUTCOMES[0]]]})
    return out


def _p(x) -> str:
    return "—" if x is None else f"{100 * x:.0f}%"


def _opt(o: dict | None) -> str:
    if o is None:
        return "none rated"
    return f"{o['option']}: {_p(o['managed_it'])}, {_p(o['failed_if_taken'])} / {_p(o['failed_if_not'])}"


def write_markdown(r: dict) -> None:
    L = ["# Remediation playbook: what Critical-tier banks did next, and how it ended", "",
         "Code: `src/remediation.py`. Each bank's **first** quarter in the Critical tier (riskiest 1% that quarter), "
         f"2005–{LAST_ENTRY.year}, compared with its report about a year later (or its last report if it failed or left "
         "the data sooner). Steps are the bank actions in the sourced catalog (`src/kpis.py`) that the chat analyst's "
         "plans are built from. **Descriptive, not causal:** banks that could raise capital were often healthier to "
         f"begin with. Rates on fewer than {MIN_N} banks are not shown. Aggregates only; no bank is named.", "",
         f"Entries: {r['entries']} banks ({r['by_era']}). With a follow-up report: {r['with_follow_up']}. "
         f"Median follow-up: {r['median_follow_days']} days (failed banks: {r['median_follow_days_failed']}).", "",
         "## Playbook in brief", "",
         "For each situation: the **recovery marker** (raising capital or returning to profit; close to an outcome, "
         "since a recapitalized, profitable bank rarely fails) and the **action management controls** that were most "
         "associated with not failing; how many banks managed each; and steps that banks which later failed took "
         "*more* often (usually forced, not a path out).", "",
         "| Situation | Banks | Failed | Recovery marker: managed it, failed if yes / no | Best controllable action: managed it, failed if yes / no | Taken more by banks that failed |",
         "|---|---|---|---|---|---|",
         *[f"| {x['situation']} | {x['banks']} | {_p(x['failed'])} | {_opt(x['marker'])} | {_opt(x['action'])} | "
           f"{'; '.join(x['taken_more_by_failed_banks']) or '—'} |" for x in r["in_brief"]], "",
         "## 1. Did the catalog's steps happen?", "",
         "Share of banks that took each step, by how they ended up.", "",
         "| Step | " + " | ".join(OUTCOMES) + " | All |", "|---|" + "---|" * (len(OUTCOMES) + 1)]
    for name, d in r["did_it_happen"].items():
        L.append(f"| {name} | " + " | ".join(f"{_p(d[g]['took'])} (n={d[g]['n']})" for g in OUTCOMES + ["All"]) + " |")
    s = r["supervisors"]
    L += ["", "## 2. Supervisors (OCC/OTS-supervised banks only)", ""]
    if "skipped" in s:
        L += [s["skipped"], ""]
    else:
        L += [f"Of {s['banks']} banks entering Critical: {_p(s['already_under_order'])} were already under a public "
              f"order and {_p(s['new_order_within_1y'])} got a new one within a year. Banks that later failed: "
              f"{_p(s['failed']['already_under_order'])} already under an order ({s['failed']['banks']} banks); banks "
              f"that did not: {_p(s['did_not_fail']['already_under_order'])} ({s['did_not_fail']['banks']} banks). "
              "FDIC- and Fed-supervised banks are not covered (reports/ENFORCEMENT.md).", ""]
    L += ["## 3. Playbook by situation", "",
          "For each situation (red flags on the entry report; a bank can be in several): how banks in it ended up, the "
          "catalog's bank actions, and each option with how often it was taken and how those banks ended up against "
          "banks in the same situation that did not take it.", ""]
    for sname, d in r["playbook"].items():
        o = d["outcomes"]
        L += [f"### {sname} ({d['banks']} banks)", "",
              f"Ended: failed {_p(o[OUTCOMES[0]])}, merged or closed without failing {_p(o[OUTCOMES[1]])}, "
              f"still open at end-2022 {_p(o[OUTCOMES[2]])}.", "",
              "Catalog bank actions: " + " / ".join(d["catalog_bank_actions"]), "",
              "| Option | Took it | Failed if taken | Failed if not | Merged if taken | Still open if taken | Still open if not |",
              "|---|---|---|---|---|---|---|"]
        for name, x in d["options"].items():
            L.append(f"| {name} | {_p(x['took'])} of {x['eligible']} | {_p(x['took_it'][OUTCOMES[0]])} | "
                     f"{_p(x['did_not'][OUTCOMES[0]])} | {_p(x['took_it'][OUTCOMES[1]])} | "
                     f"{_p(x['took_it'][OUTCOMES[2]])} | {_p(x['did_not'][OUTCOMES[2]])} |")
        L.append("")
    L += ["## How to read it", "",
          "- Building reserves shows up more at banks that failed because their losses were larger: reserves follow "
          "losses. The step is still required; it just isn't a sign of recovery.",
          "- A step that failed banks took *more* often (shrinking) is usually forced: loans running off, assets sold, "
          "brokered funding no longer allowed. It is not a recovery path on its own.",
          "- \"Merged or closed without failing\" includes rescue sales (the catalog's \"find an acquirer\") and ordinary "
          "mergers; public data can't tell them apart.",
          "- Failed banks have shorter follow-up, so some steps had less time to show.",
          "- What decided most outcomes, whether investors would put in capital, is not in any Call Report.", "",
          "No bank is named in this report (docs/SCOPE.md)."]
    (REPORTS / "REMEDIATION.md").write_text("\n".join(L) + "\n")


def run() -> dict:
    e = episodes()
    f = e[e["date_1"].notna()]
    r = {"entries": len(e), "by_era": ", ".join(f"{k}: {v}" for k, v in e["era"].value_counts().sort_index().items()),
         "with_follow_up": len(f), "median_follow_days": int(f["follow_days"].median()),
         "median_follow_days_failed": int(f.loc[f["outcome_group"] == OUTCOMES[0], "follow_days"].median()),
         "outcomes": {g: int((e["outcome_group"] == g).sum()) for g in OUTCOMES},
         "did_it_happen": did_it_happen(e), "supervisors": supervisors(), "playbook": playbook(e)}
    r["in_brief"] = in_brief(r["playbook"])
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "remediation.json").write_text(json.dumps(r, indent=2))
    write_markdown(r)
    return r


if __name__ == "__main__":
    print(json.dumps(run(), indent=1)[:3000])
