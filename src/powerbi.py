"""Power BI as code (no Desktop): ews tables in Azure SQL -> push dataset -> one-page PBIR report via the Fabric API.

    python src/powerbi.py publish [--recreate]   # dataset "Bank Early Warning" + rows (push datasets: publish = refresh)
    python src/powerbi.py report [--dry-run]     # write powerbi/report/ (PBIR) and publish it bound to the dataset

The page (docs/DASHBOARD.md) answers: in quarter Q, which banks looked most at risk, why, what would a supervisor
and the bank do about it, and what if rates rise / uninsured depositors run / loans default?
What-if inputs are small disconnected tables (Power BI "what-if parameters" without calculated tables, which push
datasets don't support); DAX measures read them with SELECTEDVALUE.
Auth: Power BI token from a separate az profile:
    AZURE_CONFIG_DIR=~/.azure-powerbi az login --allow-no-subscriptions --tenant <tenant-id>
PBIR helpers adapted from the sibling project's Power BI module.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pandas as pd

from common import ROOT, connect_sql, load_env

API = "https://api.powerbi.com/v1.0/myorg"
FABRIC = "https://api.fabric.microsoft.com/v1"
PBI_PROFILE = Path(os.environ.get("PBI_AZURE_CONFIG_DIR", Path.home() / ".azure-powerbi"))
OUT = ROOT / "powerbi" / "report"
BASE = ROOT / "powerbi" / "base"   # report.json/version.json/theme (vendored from the sibling project)
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
W, H = 1280, 720
DATASET = "Bank Early Warning"
WORKSPACE = os.environ.get("PBI_WORKSPACE", "bank-early-warning")
B = "bank_quarter"

LOAN_KEYS = {"cons": "Construction & land", "cre": "Commercial real estate", "mf": "Multifamily",
             "res": "1-4 family residential", "ci": "Commercial & industrial", "con": "Consumer"}
LINK_TOP = 25   # bank_quarter.detail_url is filled for the top 25 by risk and by expected cost (keeps the push small)
TABLES = {
    B: """SELECT bq, bank, quarter, state, outcome, failed_within_1y, risk_score, tier, lens, rank_in_quarter,
                 driver_1, driver_2, driver_3, red_flags, top_red_flag, tier_action,
                 leverage_ratio, npl_ratio, texas_ratio, uninsured_share, unrealized_loss_equity,
                 assets_m, equity_m, tier1_m, uninsured_m, cash_m, afs_fv_m, htm_fv_m, htm_cost_m, loans_m,
                 loss_to_critical_m, pd_1y, loss_rate_pred, expected_loss_m, rank_expected_loss, bank_key,
                 """ + ", ".join(f"{k}_{t}_m" for t in LOAN_KEYS for k in ("loans", "nc", "nco")) + """ FROM ews.bank_quarter""",
    "flag": "SELECT bq, flag_id, severity, value, threshold FROM ews.flag",
    "indicator": "SELECT id, label, camels, threshold, basis, supervisor, bank AS bank_action, source_titles FROM ews.kpi",
}
PARAMS = {   # disconnected what-if tables: name -> (column, values, default)
    "rate_shock": ("bp", [0, 100, 200, 300, 400], 0),
    "duration": ("years", [2, 4, 6, 8], 4),
    "deposit_run": ("pct", [0, 10, 25, 50, 75], 0),
    "loan_defaults": ("pct", [0, 2, 5, 10, 15], 0),
    "loss_given_default": ("pct", [25, 40, 60], 40),
}
RELATIONSHIPS = [
    {"name": "flag_quarter", "fromTable": "flag", "fromColumn": "quarter", "toTable": "detail_quarter", "toColumn": "quarter",
     "crossFilteringBehavior": "OneDirection"},
    {"name": "flag_bq", "fromTable": "flag", "fromColumn": "bq", "toTable": B, "toColumn": "bq",
     "crossFilteringBehavior": "OneDirection"},
    {"name": "flag_indicator", "fromTable": "flag", "fromColumn": "flag_id", "toTable": "indicator", "toColumn": "id",
     "crossFilteringBehavior": "OneDirection"},
]
_VARS = """VAR s = SELECTEDVALUE(rate_shock[bp], 0) / 10000
VAR d = SELECTEDVALUE(duration[years], 4)
VAR r = SELECTEDVALUE(deposit_run[pct], 0) / 100
VAR dr = SELECTEDVALUE(loan_defaults[pct], 0) / 100
VAR lgd = SELECTEDVALUE(loss_given_default[pct], 40) / 100
"""
# Market-value capital after the scenario: GAAP equity - hidden HTM losses - new securities losses - new credit losses.
_ROW_LOSS = f"(({B}[htm_cost_m] - {B}[htm_fv_m]) + ({B}[afs_fv_m] + {B}[htm_fv_m]) * d * s + {B}[loans_m] * dr * lgd)"
_ROW_RATIO = f"DIVIDE({B}[equity_m] - {_ROW_LOSS}, {B}[assets_m] - {_ROW_LOSS})"
_ROW_GAP = f"({B}[uninsured_m] * r - ({B}[cash_m] + ({B}[afs_fv_m] + {B}[htm_fv_m]) * (1 - d * s)))"
MEASURES = {
    B: {
        "Banks": f"COUNTROWS({B})",
        "Critical": f"CALCULATE(COUNTROWS({B}), {B}[tier] = \"Critical\") + 0",
        "Critical that failed within a year": f"DIVIDE(CALCULATE(SUM({B}[failed_within_1y]), {B}[tier] = \"Critical\"), "
                                              f"CALCULATE(COUNT({B}[failed_within_1y]), {B}[tier] = \"Critical\"))",
        "Risk score": f"MAX({B}[risk_score])",
        "Failure probability (1y)": f"MAX({B}[pd_1y])",
        "Loss rate if failed": f"MAX({B}[loss_rate_pred])",
        "Expected failures": f"SUM({B}[pd_1y])",
        "Expected cost to the fund ($M)": f"SUM({B}[expected_loss_m])",
        "Defaulted loans to fail ($M)": "VAR lgd = SELECTEDVALUE(loss_given_default[pct], 40) / 100 "
                                        f"RETURN DIVIDE(SUM({B}[loss_to_critical_m]), lgd)",
        "Defaulted loans to fail (% of loans)": "VAR lgd = SELECTEDVALUE(loss_given_default[pct], 40) / 100 "
                                                f"RETURN DIVIDE(DIVIDE(SUM({B}[loss_to_critical_m]), lgd), SUM({B}[loans_m]))",
        "Scenario capital ratio": _VARS + f"RETURN DIVIDE(SUMX({B}, {B}[equity_m] - {_ROW_LOSS}), SUMX({B}, {B}[assets_m] - {_ROW_LOSS}))",
        "Scenario loss ($M)": _VARS + f"RETURN SUMX({B}, {_ROW_LOSS})",
        "Run shortfall ($M)": _VARS + f"RETURN SUMX({B}, MAX(0, {_ROW_GAP}))",
        "Below 2% under scenario": _VARS + f"RETURN COUNTROWS(FILTER({B}, {_ROW_RATIO} <= 0.02)) + 0",
        "Can't cover the run": _VARS + f"RETURN COUNTROWS(FILTER({B}, {_ROW_GAP} > 0)) + 0",
        "Assets at banks below 2% ($B)": _VARS + f"RETURN SUMX(FILTER({B}, {_ROW_RATIO} <= 0.02), {B}[assets_m]) / 1000 + 0",
        "Scenario status": _VARS + f"""VAR ratio = {_ROW_RATIO.replace(B + '[', 'MAX(' + B + '[').replace('_m]', '_m])')}
RETURN IF(HASONEVALUE({B}[bq]), IF(ratio <= 0.02, "Capital at or below 2%", IF(MAXX({B}, {_ROW_GAP}) > 0, "Cannot cover the run", "Holds")))""",
    },
    "flag": {"Flags": "COUNTROWS(flag)"},
}
# bank-detail page: the quarter comes from the detail_quarter slicer / link filter, else the bank's latest report
_Q = "VAR q = [Detail quarter]\n"
_LT = "VAR t = SELECTEDVALUE(loan_type[key])\n"


def _loan_switch(kind: str) -> str:
    return _Q + _LT + "RETURN SWITCH(t, " + ", ".join(
        f'"{k}", CALCULATE(SUM({B}[{kind}_{k}_m]), {B}[quarter] = q)' for k in LOAN_KEYS) + ")"


MEASURES[B].update({
    "Detail quarter": f"SELECTEDVALUE(detail_quarter[quarter], CALCULATE(MAX({B}[quarter])))",
    "Detail bank": f"SELECTEDVALUE({B}[bank], \"Pick a bank (or open a link from the chat or a Top 5 table)\")",
    "Detail risk score": _Q + f"RETURN CALCULATE(MAX({B}[risk_score]), {B}[quarter] = q)",
    "Detail tier": _Q + f"RETURN CALCULATE(MAX({B}[tier]), {B}[quarter] = q)",
    "Detail failure probability": _Q + f"RETURN CALCULATE(MAX({B}[pd_1y]), {B}[quarter] = q)",
    "Detail Tier 1 leverage": _Q + f"RETURN CALCULATE(MAX({B}[leverage_ratio]), {B}[quarter] = q)",
    "Detail outcome": f"SELECTEDVALUE({B}[outcome])",
    "Detail defaulted loans to fail ($M)": _Q + "VAR lgd = SELECTEDVALUE(loss_given_default[pct], 40) / 100\n"
                                           f"RETURN DIVIDE(CALCULATE(SUM({B}[loss_to_critical_m]), {B}[quarter] = q), lgd)",
    "Loan balance ($M)": _loan_switch("loans"),
    "Noncurrent ($M)": _loan_switch("nc"),
    "Net charge-offs, annualized ($M)": _loan_switch("nco"),
    "Noncurrent % of book": "DIVIDE([Noncurrent ($M)], [Loan balance ($M)])",
    "Charge-off rate (annualized)": "DIVIDE([Net charge-offs, annualized ($M)], [Loan balance ($M)])",
    "Noncurrent vs Tier 1 capital": _Q + f"RETURN DIVIDE([Noncurrent ($M)], CALCULATE(SUM({B}[tier1_m]), {B}[quarter] = q))",
})
FORMATS = {"Failure probability (1y)": "0.0%", "Loss rate if failed": "0%", "Expected failures": "0.0",
           "Expected cost to the fund ($M)": "\\$#,0.0",
           "Critical that failed within a year": "0%", "Risk score": "0.0", "Defaulted loans to fail ($M)": "\\$#,0.0",
           "Defaulted loans to fail (% of loans)": "0.0%", "Scenario capital ratio": "0.0%", "Scenario loss ($M)": "\\$#,0.0",
           "Run shortfall ($M)": "\\$#,0.0", "Assets at banks below 2% ($B)": "\\$#,0.0"}
FORMATS.update({"Detail risk score": "0.0", "Detail failure probability": "0.00%", "Detail Tier 1 leverage": "0.0%",
                "Detail defaulted loans to fail ($M)": "\\$#,0.0", "Loan balance ($M)": "\\$#,0.0", "Noncurrent ($M)": "\\$#,0.0",
                "Net charge-offs, annualized ($M)": "\\$#,0.0", "Noncurrent % of book": "0.0%",
                "Charge-off rate (annualized)": "0.0%", "Noncurrent vs Tier 1 capital": "0%"})
COLUMN_FORMATS = {"leverage_ratio": "0.0%", "npl_ratio": "0.0%", "texas_ratio": "0%", "uninsured_share": "0%",
                  "unrealized_loss_equity": "0%", "assets_m": "\\$#,0", "risk_score": "0.0", "value": "0.00",
                  "threshold": "0.00"}
DATA_CATEGORY = {"detail_url": "WebUrl"}


# ------------------------------------------------------------------ auth + REST
def token(resource: str) -> str:
    if os.environ.get("PBI_USE_MANAGED_IDENTITY") == "1":   # the pipeline's container job (needs workspace access)
        from azure.identity import DefaultAzureCredential
        return DefaultAzureCredential().get_token(f"{resource.rstrip('/')}/.default").token
    env = dict(os.environ, AZURE_CONFIG_DIR=str(PBI_PROFILE))
    out = subprocess.run(["az", "account", "get-access-token", "--resource", resource, "--query", "accessToken", "-o", "tsv"],
                         capture_output=True, text=True, env=env)
    if out.returncode:
        raise SystemExit("No Power BI login. Run:\n  AZURE_CONFIG_DIR=~/.azure-powerbi az login --allow-no-subscriptions "
                         "--tenant <tenant-id>\n" + out.stderr[-300:])
    return out.stdout.strip()


def session(resource="https://analysis.windows.net/powerbi/api"):
    import requests
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {token(resource)}"
    return s


def pbi_type(s) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "Boolean"
    if pd.api.types.is_integer_dtype(s):
        return "Int64"
    if pd.api.types.is_float_dtype(s):
        return "Double"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "DateTime"
    return "String"


def read_frames() -> dict[str, pd.DataFrame]:
    conn = connect_sql()
    frames = {}
    for t, q in TABLES.items():
        cur = conn.cursor()
        cur.execute(q)
        cols = [d[0] for d in cur.description]
        frames[t] = pd.DataFrame.from_records([tuple(r) for r in cur.fetchall()], columns=cols)
    frames[B]["rank_in_quarter"] = frames[B]["rank_in_quarter"].astype("Int64")
    frames[B]["rank_expected_loss"] = frames[B]["rank_expected_loss"].astype("Int64")
    frames["flag"]["severity"] = frames["flag"]["severity"].astype("Int64")
    for name, (c, values, _) in PARAMS.items():
        frames[name] = pd.DataFrame({c: pd.array(values, dtype="Int64")})
    frames[B]["detail_url"] = pd.Series([None] * len(frames[B]), dtype="object")   # filled once the report id is known
    frames["flag"] = frames["flag"].merge(frames[B][["bq", "quarter"]], on="bq", how="left")
    frames["detail_quarter"] = pd.DataFrame({"quarter": sorted(frames[B]["quarter"].unique())})
    frames["loan_type"] = pd.DataFrame({"key": list(LOAN_KEYS), "label": list(LOAN_KEYS.values()),
                                        "sort": pd.array(range(1, len(LOAN_KEYS) + 1), dtype="Int64")})
    return frames


def add_detail_links(frames: dict, report_url: str | None) -> None:
    """bank_quarter.detail_url (WebUrl) for the top LINK_TOP banks per quarter by risk and by expected cost."""
    from common import detail_url
    b = frames[B]
    top = (b["rank_in_quarter"].fillna(10**6) <= LINK_TOP) | (b["rank_expected_loss"].fillna(10**6) <= LINK_TOP)
    b["detail_url"] = None
    if report_url:
        b.loc[top, "detail_url"] = [detail_url(report_url, k, q) for k, q in zip(b.loc[top, "bank_key"], b.loc[top, "quarter"])]
    b["detail_url"] = b["detail_url"].astype("object")


def workspace_id(s) -> str:
    g = s.get(f"{API}/groups", params={"$filter": f"name eq '{WORKSPACE}'"}).json()["value"]
    if g:
        return g[0]["id"]
    r = s.post(f"{API}/groups?workspaceV2=True", json={"name": WORKSPACE})
    r.raise_for_status()
    return r.json()["id"]


def publish(recreate: bool = False):
    import requests
    s = session()
    gid = workspace_id(s)
    base = f"{API}/groups/{gid}"
    frames = read_frames()
    if recreate:
        for d in s.get(f"{base}/datasets").json()["value"]:
            if d["name"] == DATASET:
                s.delete(f"{base}/datasets/{d['id']}").raise_for_status()
                print(f"deleted dataset {d['id']}")
    tables = [{"name": t, "columns": [{"name": c, "dataType": pbi_type(df[c]),
                                       **({"formatString": COLUMN_FORMATS[c]} if c in COLUMN_FORMATS else {}),
                                       **({"dataCategory": DATA_CATEGORY[c]} if c in DATA_CATEGORY else {})} for c in df.columns],
               "measures": [{"name": m, "expression": e, **({"formatString": FORMATS[m]} if m in FORMATS else {})}
                            for m, e in MEASURES.get(t, {}).items()]} for t, df in frames.items()]
    existing = [d for d in s.get(f"{base}/datasets").json()["value"] if d["name"] == DATASET]
    if existing:
        did = existing[0]["id"]
        for tdef in tables:
            r = s.put(f"{base}/datasets/{did}/tables/{tdef['name']}", json=tdef)
            if not r.ok:
                raise SystemExit(f"update {tdef['name']}: {r.status_code} {r.text[:300]} (rerun with --recreate)")
    else:
        r = s.post(f"{base}/datasets", json={"name": DATASET, "defaultMode": "Push", "tables": tables,
                                              "relationships": RELATIONSHIPS})
        if not r.ok:
            raise SystemExit(f"create dataset failed: {r.status_code} {r.text[:800]}")
        did = r.json()["id"]
    # detail links need the report's id: deleting a dataset deletes its report, so (re)create the report first
    rep = next((r for r in s.get(f"{base}/reports").json()["value"] if r["name"] == DATASET), None)
    if rep is None:
        report(dry_run=False)
        rep = next(r for r in s.get(f"{base}/reports").json()["value"] if r["name"] == DATASET)
    report_url = f"https://app.powerbi.com/groups/{gid}/reports/{rep['id']}"
    add_detail_links(frames, report_url)
    print(f"report: {report_url}  (set EWS_REPORT_URL to this for the chat's links)")
    for t, df in frames.items():
        rows = json.loads(df.to_json(orient="records", date_format="iso"))
        s.delete(f"{base}/datasets/{did}/tables/{t}/rows").raise_for_status()
        for i in range(0, len(rows), 10000):
            for attempt in range(6):
                r = s.post(f"{base}/datasets/{did}/tables/{t}/rows", json={"rows": rows[i:i + 10000]})
                if r.status_code != 429:
                    break
                time.sleep(int(r.headers.get("Retry-After", 30)))
            if not r.ok:
                raise SystemExit(f"push {t} rows {i}: {r.status_code} {r.text[:300]}")
        print(f"{t:20} {len(rows):8,} rows")
    print(f"dataset: https://app.powerbi.com/groups/{gid}/datasets/{did}")
    return gid, did


# ------------------------------------------------------------------ PBIR helpers
def vid(*parts):
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:20]


def col(t, c):
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}


def meas(t, m):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": t}}, "Property": m}}


def agg(t, c, fn=0):   # 0 = Sum, 1 = Avg, 3 = Min, 4 = Max
    return {"Aggregation": {"Expression": col(t, c), "Function": fn}}


def proj(field, label=None):
    if "Measure" in field:
        t, p = field["Measure"]["Expression"]["SourceRef"]["Entity"], field["Measure"]["Property"]
        ref, native = f"{t}.{p}", p
    elif "Aggregation" in field:
        c = field["Aggregation"]["Expression"]["Column"]
        t, p = c["Expression"]["SourceRef"]["Entity"], c["Property"]
        fn = {0: "Sum", 1: "Avg", 3: "Min", 4: "Max"}[field["Aggregation"]["Function"]]
        ref, native = f"{fn}({t}.{p})", f"{fn} of {p}"
    else:
        t, p = field["Column"]["Expression"]["SourceRef"]["Entity"], field["Column"]["Property"]
        ref, native = f"{t}.{p}", p
    out = {"field": field, "queryRef": ref, "nativeQueryRef": native}
    if label:
        out["displayName"] = label
    return out


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def _src(c):
    return {"Column": {"Expression": {"SourceRef": {"Source": "x"}}, "Property": c}}


def where_in(t, c, values):
    return {"Version": 2, "From": [{"Name": "x", "Entity": t, "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [_src(c)], "Values": [[{"Literal": {"Value": v}}] for v in values]}}}]}


def filt_in(name, t, c, values):
    return {"name": name, "field": col(t, c), "type": "Categorical", "filter": where_in(t, c, values)}


def filt_le(name, t, c, value):
    cond = {"Comparison": {"ComparisonKind": 4, "Left": _src(c), "Right": {"Literal": {"Value": value}}}}
    return {"name": name, "field": col(t, c), "type": "Advanced",
            "filter": {"Version": 2, "From": [{"Name": "x", "Entity": t, "Type": 0}], "Where": [{"Condition": cond}]}}


NO_TOTALS = {"total": [{"properties": {"totals": lit("false")}}]}


def visual(page, key, vtype, x, y, w, h, buckets=None, title=None, filters=None, objects=None, z=0, sort=None):
    v = {"visualType": vtype}
    if buckets:
        v["query"] = {"queryState": {b: {"projections": [proj(*f) if isinstance(f, tuple) else proj(f) for f in fs]}
                                     for b, fs in buckets.items()}}
        if sort:
            v["query"]["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}], "isDefaultSort": False}
    if objects:
        v["objects"] = objects
    if title:
        v["visualContainerObjects"] = {"title": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'")}}]}
    v["drillFilterOtherVisuals"] = True
    out = {"$schema": f"{SCHEMA}/visualContainer/2.14.0/schema.json", "name": vid(page, key),
           "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}, "visual": v}
    if filters:
        out["filterConfig"] = {"filters": filters}
    return key, out


URL_ICON = {"values": [{"properties": {"urlIcon": lit("true")}}]}


def table(page, key, x, y, w, h, buckets, objects=None, **kw):
    return visual(page, key, "tableEx", x, y, w, h, buckets, objects=objects or NO_TOTALS, **kw)


def text(page, key, x, y, w, h, runs):
    paras = [{"textRuns": [{"value": t, **({"textStyle": s} if s else {}), **({"url": u} if u else {})}
                           for t, s, *rest in p for u in [rest[0] if rest else None]]} for p in runs]
    return visual(page, key, "textbox", x, y, w, h, objects={"general": [{"properties": {"paragraphs": paras}}]})


def card(page, key, x, y, m, w=200, h=88, font=20):
    return visual(page, key, "card", x, y, w, h, {"Values": [m]},
                  objects={"categoryLabels": [{"properties": {"fontSize": lit("9D")}}],
                           "labels": [{"properties": {"labelDisplayUnits": lit("1D"), "fontSize": lit(f"{font}D")}}]})


def slicer(page, key, x, y, w, h, t, c, title, default=None):
    objects = {"data": [{"properties": {"mode": lit("'Dropdown'")}}],
               "selection": [{"properties": {"singleSelect": lit("true")}}]}
    if default is not None:
        objects["general"] = [{"properties": {"filter": {"filter": where_in(t, c, [default])}}}]
    return visual(page, key, "slicer", x, y, w, h, {"Values": [(col(t, c), title)]}, objects=objects)   # header = label


H1 = {"fontWeight": "bold", "fontSize": "16pt"}
NOTE = {"fontSize": "9pt", "color": "#605E5C"}
LINK = {"fontSize": "10pt", "color": "#0F6CBD", "fontWeight": "bold"}


def page_dashboard(chat_url: str):
    p = "dashboard"
    return p, "Bank early warning", [
        text(p, "title", 16, 2, 980, 76, [[("Which banks looked most at risk, why, and what would help?", H1)],
             [("Public FDIC Call Report data, 2005-2022 reports. Banks that failed are named; all others are pseudonyms. "
               "Historical research only: not a rating of any bank today. Not affiliated with any agency.", NOTE)]]),
        text(p, "chat", 1000, 8, 264, 64, [[("Ask the analyst (chat) →", LINK, chat_url)],
                                            [("Answers cite FDIC guidance and this data", NOTE)]]),
        slicer(p, "quarter", 16, 80, 170, 64, B, "quarter", "Report quarter", default=f"'{os.environ.get('PBI_DEFAULT_QUARTER', '2022 Q4')}'"),
        slicer(p, "state", 192, 80, 130, 64, B, "state", "State"),
        slicer(p, "shock", 328, 80, 150, 64, "rate_shock", "bp", "What if rates rise (bp)"),
        slicer(p, "dur", 484, 80, 150, 64, "duration", "years", "Securities duration (yrs)"),
        slicer(p, "run", 640, 80, 150, 64, "deposit_run", "pct", "Uninsured deposits leave (%)"),
        slicer(p, "def", 796, 80, 150, 64, "loan_defaults", "pct", "Loans default (%)"),
        slicer(p, "lgd", 952, 80, 150, 64, "loss_given_default", "pct", "Loss given default (%)"),
        card(p, "banks", 1108, 80, (meas(B, "Banks"), "Banks reporting"), w=156, h=64),
        card(p, "critical", 16, 150, (meas(B, "Critical"), "Critical tier (riskiest 1%)"), w=200),
        card(p, "hit", 222, 150, (meas(B, "Critical that failed within a year"), "...of which failed within a year"), w=200),
        card(p, "expfail", 428, 150, (meas(B, "Expected failures"), "Expected failures next year (calibrated)"), w=200),
        card(p, "expcost", 634, 150, (meas(B, "Expected cost to the fund ($M)"), "Expected cost to the fund, $M (banks within past-failure size)"), w=210),
        card(p, "below2", 850, 150, (meas(B, "Below 2% under scenario"), "Scenario: capital at or below 2%"), w=205),
        card(p, "run_fail", 1061, 150, (meas(B, "Can't cover the run"), "Scenario: cannot cover the run"), w=203),
        table(p, "top5", 16, 244, 800, 240,
              {"Values": [(col(B, "rank_in_quarter"), "#"), (col(B, "bank"), "Bank"), (col(B, "detail_url"), "Detail"),
                          (col(B, "state"), "St"),
                          (agg(B, "assets_m"), "Assets $M"), (meas(B, "Risk score"), "Score"), (col(B, "tier"), "Tier"),
                          (col(B, "lens"), "Lens"), (meas(B, "Failure probability (1y)"), "Fail prob."),
                          (col(B, "driver_1"), "Main reason"), (col(B, "top_red_flag"), "Worst red flag"),
                          (meas(B, "Defaulted loans to fail ($M)"), "Defaults to fail $M"), (col(B, "outcome"), "What happened")]},
              objects={**NO_TOTALS, **URL_ICON},
              title="Top 5 banks at risk this quarter (click a row to see its red flags and actions)",
              filters=[filt_le("top5", B, "rank_in_quarter", "5L")], sort=(col(B, "rank_in_quarter"), "Ascending")),
        table(p, "cost5", 822, 244, 442, 240,
              {"Values": [(col(B, "rank_expected_loss"), "#"), (col(B, "bank"), "Bank"), (col(B, "detail_url"), "Detail"),
                          (meas(B, "Failure probability (1y)"), "Fail prob."), (meas(B, "Loss rate if failed"), "Loss if failed"),
                          (meas(B, "Expected cost to the fund ($M)"), "Expected cost $M")]},
              objects={**NO_TOTALS, **URL_ICON},
              title="Where the insurance fund's money is most at risk (top 5 by expected cost)",
              filters=[filt_le("cost5", B, "rank_expected_loss", "5L")], sort=(col(B, "rank_expected_loss"), "Ascending")),
        table(p, "actions", 16, 490, 640, 222,
              {"Values": [(col("indicator", "label"), "Red flag"), (col("indicator", "camels"), "CAMELS"), (col("indicator", "basis"), "Basis"),
                          (col("indicator", "supervisor"), "What a supervisor typically does"),
                          (col("indicator", "bank_action"), "What the bank can do"), (meas("flag", "Flags"), "Banks")]},
              title="Remediation: supervisory steps and bank actions for the flags shown",
              sort=(meas("flag", "Flags"), "Descending")),
        table(p, "scenario", 662, 490, 602, 222,
              {"Values": [(col(B, "bank"), "Bank"), (col(B, "tier"), "Tier"), (meas(B, "Scenario capital ratio"), "Capital after scenario"),
                          (meas(B, "Scenario status"), "Status"), (meas(B, "Run shortfall ($M)"), "Run shortfall $M"),
                          (meas(B, "Defaulted loans to fail (% of loans)"), "Defaults to fail (% loans)")]},
              title="Weakest banks under the what-if scenario (lowest capital first)",
              sort=(meas(B, "Scenario capital ratio"), "Ascending")),
    ]


def page_detail(chat_url: str):
    from common import DETAIL_PAGE_KEY
    p = DETAIL_PAGE_KEY
    search = {"data": [{"properties": {"mode": lit("'Dropdown'")}}], "selection": [{"properties": {"singleSelect": lit("true")}}],
              "general": [{"properties": {"selfFilterEnabled": lit("true")}}]}
    return p, "Bank detail", [
        text(p, "title", 16, 2, 860, 76, [[("Bank detail: red flags, loan book and history", H1)],
             [("Opened from a chat answer or a Top 5 link, this page is filtered to one bank (clear the filter to pick "
               "another). Red flags are stored for Elevated+ banks and banks that later failed. Loan-level records are "
               "not public: the finest grain is each loan book in the quarterly report.", NOTE)]]),
        text(p, "chat", 1000, 8, 264, 64, [[("Ask the analyst for a remediation plan →", LINK, chat_url)],
                                           [("It drafts phases from these flags and loan books", NOTE)]]),
        visual(p, "bank", "slicer", 16, 80, 330, 64, {"Values": [(col(B, "bank"), "Bank")]}, objects=search),
        visual(p, "quarter", "slicer", 352, 80, 170, 64, {"Values": [(col("detail_quarter", "quarter"), "Quarter (flags, loans)")]},
               objects={k: v for k, v in search.items() if k != "general"}),
        card(p, "name", 528, 80, (meas(B, "Detail bank"), "Bank"), w=380, h=68, font=12),
        card(p, "q", 914, 80, (meas(B, "Detail quarter"), "Quarter shown"), w=120, h=68, font=12),
        card(p, "outcome", 1040, 80, (meas(B, "Detail outcome"), "What happened"), w=224, h=68, font=12),
        card(p, "score", 16, 152, (meas(B, "Detail risk score"), "Risk score"), w=200, h=80, font=16),
        card(p, "tier", 222, 152, (meas(B, "Detail tier"), "Tier"), w=200, h=80, font=16),
        card(p, "pd", 428, 152, (meas(B, "Detail failure probability"), "Failure probability (1y)"), w=200, h=80, font=16),
        card(p, "lev", 634, 152, (meas(B, "Detail Tier 1 leverage"), "Tier 1 leverage ratio"), w=200, h=80, font=16),
        card(p, "dtf", 840, 152, (meas(B, "Detail defaulted loans to fail ($M)"), "Defaulted loans to reach 2% capital, $M"), w=424, h=80, font=16),
        table(p, "loans", 16, 236, 640, 220,
              {"Values": [(col("loan_type", "label"), "Loan book"), (meas(B, "Loan balance ($M)"), "Balance $M"),
                          (meas(B, "Noncurrent ($M)"), "Noncurrent $M"), (meas(B, "Noncurrent % of book"), "Noncurrent %"),
                          (meas(B, "Charge-off rate (annualized)"), "Charge-offs % (ann.)"),
                          (meas(B, "Noncurrent vs Tier 1 capital"), "Noncurrent vs Tier 1")]},
              title="Loan book by type for the quarter shown (worst first)", sort=(meas(B, "Noncurrent ($M)"), "Descending")),
        visual(p, "trend", "lineChart", 662, 236, 602, 220, {"Category": [(col(B, "quarter"), "Quarter")],
                                                             "Y": [(meas(B, "Risk score"), "Risk score")]},
               title="Risk score over time (0-100; Critical = 99+)", sort=(col(B, "quarter"), "Ascending")),
        table(p, "flags", 16, 462, 760, 250,
              {"Values": [(col("flag", "quarter"), "Quarter"), (col("indicator", "label"), "Red flag"),
                          (col("flag", "value"), "Bank's value"), (col("flag", "threshold"), "Threshold (rule in force)"),
                          (col("indicator", "camels"), "CAMELS"), (col("indicator", "supervisor"), "What a supervisor typically does"),
                          (col("indicator", "bank_action"), "What the bank can do")]},
              title="Red flags (with the bank's value vs the threshold)", sort=(col("flag", "quarter"), "Descending")),
        table(p, "history", 782, 462, 482, 250,
              {"Values": [(col(B, "quarter"), "Quarter"), (agg(B, "risk_score", 4), "Score"), (col(B, "tier"), "Tier"),
                          (agg(B, "rank_in_quarter", 3), "Rank"), (agg(B, "leverage_ratio", 4), "Tier 1 lev."),
                          (agg(B, "npl_ratio", 4), "Noncurrent"), (agg(B, "texas_ratio", 4), "Texas")]},
              title="Quarter by quarter", sort=(col(B, "quarter"), "Descending")),
    ]


def write_definition(dataset_id: str, workspace: str, chat_url: str):
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(BASE / "StaticResources", OUT / "StaticResources")
    (OUT / "definition").mkdir(parents=True)
    for f in ("report.json", "version.json"):
        shutil.copy(BASE / "definition" / f, OUT / "definition" / f)
    shutil.copy(BASE / ".platform", OUT / ".platform")
    (OUT / "definition.pbir").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0",
        "datasetReference": {"byConnection": {"connectionString":
            f"Data Source=powerbi://api.powerbi.com/v1.0/myorg/{workspace};initial catalog=\"{DATASET}\";"
            f"integrated security=ClaimsToken;semanticmodelid={dataset_id}"}}}, indent=2))
    pdir = OUT / "definition" / "pages"
    order, n = [], 0
    for key, name, visuals in (page_dashboard(chat_url), page_detail(chat_url)):
        pid = vid("page", key)
        order.append(pid)
        (pdir / pid / "visuals").mkdir(parents=True)
        (pdir / pid / "page.json").write_text(json.dumps({"$schema": f"{SCHEMA}/page/2.1.0/schema.json", "name": pid,
                                                          "displayName": name, "displayOption": "FitToPage",
                                                          "height": H, "width": W}, indent=2))
        for _, v in visuals:
            (pdir / pid / "visuals" / v["name"]).mkdir()
            (pdir / pid / "visuals" / v["name"] / "visual.json").write_text(json.dumps(v, indent=2))
        n += len(visuals)
    (pdir / "pages.json").write_text(json.dumps({"$schema": f"{SCHEMA}/pagesMetadata/1.1.0/schema.json",
                                                 "pageOrder": order, "activePageName": order[0]}, indent=2))
    return n


def wait(s, resp):
    if resp.status_code in (200, 201):
        return resp.json() if resp.content else None
    if resp.status_code != 202:
        raise SystemExit(f"Fabric API {resp.status_code}: {resp.text[:800]}")
    op = resp.headers["x-ms-operation-id"]
    for _ in range(60):
        time.sleep(int(resp.headers.get("Retry-After", 5)))
        st = s.get(f"{FABRIC}/operations/{op}").json()
        if st["status"] == "Succeeded":
            r = s.get(f"{FABRIC}/operations/{op}/result")
            return r.json() if r.ok and r.content else None
        if st["status"] == "Failed":
            raise SystemExit(f"Fabric operation failed: {json.dumps(st)[:800]}")
    raise SystemExit("Fabric operation timed out")


def report(dry_run: bool):
    chat_url = os.environ.get("EWS_APP_URL", "https://example.invalid") + "/analyst"
    if dry_run:
        n = write_definition("00000000-0000-0000-0000-000000000000", WORKSPACE, chat_url)
        print(f"wrote {OUT.relative_to(ROOT)}: 2 pages, {n} visuals (dry run)")
        return
    s = session()
    gid = workspace_id(s)
    did = next(d["id"] for d in s.get(f"{API}/groups/{gid}/datasets").json()["value"] if d["name"] == DATASET)
    rep = next((r for r in s.get(f"{API}/groups/{gid}/reports").json()["value"] if r["name"] == DATASET), None)
    n = write_definition(did, WORKSPACE, chat_url)
    fab = session("https://api.fabric.microsoft.com")
    parts = [{"path": p.relative_to(OUT).as_posix(), "payloadType": "InlineBase64",
              "payload": base64.b64encode(p.read_bytes()).decode()} for p in sorted(OUT.rglob("*")) if p.is_file()]
    body = {"definition": {"parts": parts}}
    if rep:
        wait(fab, fab.post(f"{FABRIC}/workspaces/{gid}/reports/{rep['id']}/updateDefinition", json=body))
        rid = rep["id"]
    else:
        res = wait(fab, fab.post(f"{FABRIC}/workspaces/{gid}/reports", json={"displayName": DATASET, **body}))
        rid = res["id"] if res else "?"
    print(f"published 2 pages / {n} visuals: https://app.powerbi.com/groups/{gid}/reports/{rid}")


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["publish", "report"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--recreate", action="store_true")
    a = ap.parse_args()
    publish(a.recreate) if a.cmd == "publish" else report(a.dry_run)


if __name__ == "__main__":
    main()
