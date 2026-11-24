"""One pipeline step, run inside the Container Apps job that Azure Data Factory starts (pipeline/adf.py).

    python pipeline/run_step.py <step>      steps: fetch, validate_raw, build, validate_model, load, publish

Each step: pull state from blob storage -> run -> check its quality gate -> push outputs -> log a row to
ews.pipeline_log. A failed gate exits non-zero, so Data Factory stops the run before anything is published.
Runs locally too (az login identity) with EWS_LOCAL=1: no blob sync, same gates.
"""
from __future__ import annotations

import io
import json
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

CONTAINER = "pipeline"
SYNC = {   # local folder -> blob prefix; what each step needs (pull) and produces (push)
    "raw": ROOT / "data" / "raw", "processed": ROOT / "data" / "processed", "reports": ROOT / "reports",
}
NEEDS = {"fetch": ["raw"], "validate_raw": ["raw"], "build": ["raw", "processed"], "validate_model": ["processed", "reports"],
         "load": ["processed", "reports"], "publish": []}
MAKES = {"fetch": ["raw", "processed"], "validate_raw": [], "build": ["processed", "reports"], "validate_model": [],
         "load": [], "publish": []}
LOCAL = os.environ.get("EWS_LOCAL") == "1"
import yaml  # noqa: E402

GATES = yaml.safe_load((ROOT / "config" / "pipeline.yaml").read_text())["gates"]


class GateFailed(Exception):
    pass


def gate(ok: bool, msg: str, checks: list) -> None:
    checks.append({"check": msg, "ok": bool(ok)})
    print(("PASS " if ok else "FAIL ") + msg, flush=True)


# ------------------------------------------------------------------ blob sync (managed identity)
def _container():
    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import ContainerClient
    return ContainerClient(f"https://{os.environ['PIPELINE_STORAGE']}.blob.core.windows.net", CONTAINER,
                           credential=DefaultAzureCredential())


def pull(prefixes: list[str]) -> None:
    if LOCAL:
        return
    c = _container()
    for pre in prefixes:
        n = 0
        for b in c.list_blobs(name_starts_with=pre + "/"):
            dest = SYNC[pre] / b.name[len(pre) + 1:]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(c.download_blob(b.name).readall())
            n += 1
        print(f"pulled {n} files from {pre}/", flush=True)


def push(prefixes: list[str]) -> None:
    if LOCAL:
        return
    c = _container()
    for pre in prefixes:
        n = 0
        for f in SYNC[pre].rglob("*"):
            if f.is_file() and f.suffix in (".parquet", ".csv", ".json", ".md", ".pdf", ".html", ".png", ".yaml"):
                c.upload_blob(f"{pre}/{f.relative_to(SYNC[pre]).as_posix()}", f.read_bytes(), overwrite=True)
                n += 1
        print(f"pushed {n} files to {pre}/", flush=True)


def pseudonym_key() -> None:
    """The pseudonym key lives in Key Vault (never in the image or blob)."""
    key_file = ROOT / "private" / "pseudonym.key"
    if key_file.exists():
        return
    from azure.identity import DefaultAzureCredential
    from azure.keyvault.secrets import SecretClient
    v = SecretClient(os.environ["KEY_VAULT_URI"], DefaultAzureCredential()).get_secret("ews-pseudonym-key").value
    key_file.parent.mkdir(exist_ok=True)
    key_file.write_text(v)


# ------------------------------------------------------------------ steps
def step_fetch(checks):
    import fetch
    f = fetch.fetch_failures(force=True)          # FDIC revises cost estimates: always refresh failures
    for q in fetch.quarters():
        fetch.fetch_quarter(q)                    # historical quarters: cached unless missing
    fetch.fetch_fred()
    import guidance
    guidance.build()
    gate(len(f) > 4000, f"failures table has {len(f):,} rows (all years since 1934)", checks)


def step_validate_raw(checks):
    """Grounding gates (docs/GROUNDING.md), automated: our labels must match the FDIC's own failed bank list."""
    import pandas as pd
    import requests

    from sources import FIELDS, RAW, USER_AGENT, quarters
    files = sorted((RAW / "financials").glob("*.parquet"))
    gate(len(files) == len(quarters()), f"{len(files)} of {len(quarters())} quarters present", checks)
    if not files:
        return
    small = []
    for f in files:
        df = pd.read_parquet(f, columns=["CERT"])
        if not GATES["raw"]["min_banks_per_quarter"] <= len(df) <= GATES["raw"]["max_banks_per_quarter"]:
            small.append((f.stem, len(df)))
    gate(not small, f"every quarter has {GATES['raw']['min_banks_per_quarter']:,}-{GATES['raw']['max_banks_per_quarter']:,} banks {small[:3]}", checks)
    cols = set(pd.read_parquet(files[-1]).columns)
    gate(set(FIELDS) <= cols, f"all {len(FIELDS)} Call Report fields present", checks)
    raw = requests.get("https://www.fdic.gov/bank-failures/download-data.csv", headers={"User-Agent": USER_AGENT},
                       timeout=120).content.decode("cp1252")
    off = pd.read_csv(io.StringIO(raw))
    off.columns = [c.replace("\xa0", " ").strip() for c in off.columns]
    off["date"] = pd.to_datetime(off["Closing Date"].str.strip(), format="mixed")
    off = off[(off["date"] >= "2001-01-01") & (off["date"] <= "2023-12-31")]
    ours = pd.read_parquet(RAW / "failures.parquet")
    ours = ours[(ours["RESTYPE"] == "FAILURE") & (ours["FAILDATE"].dt.year >= 2001)]
    m = off.merge(ours, left_on="Cert", right_on="CERT", how="outer", indicator=True)
    gate(len(off) == len(ours), f"failure count matches the FDIC failed bank list ({len(ours)} vs {len(off)})", checks)
    gate((m["_merge"] == "both").all(), "every failure matches by certificate number", checks)
    both = m[m["_merge"] == "both"]
    gate((both["date"] == both["FAILDATE"]).all(), "every closing date matches", checks)


def step_build(checks):
    import json as _j

    import panel
    import score
    import severity
    import train
    from sources import PROCESSED, REPORTS
    pseudonym_key()
    p = panel.build()
    gate(p["labeled"].sum() > 600_000, f"panel built: {len(p):,} rows", checks)
    r = train.run(p)
    (REPORTS / "results.json").write_text(_j.dumps(r, indent=2, default=str))
    (REPORTS / "RESULTS.md").write_text(train.write_markdown(r))
    (REPORTS / "severity.json").write_text(_j.dumps(severity.evaluate(severity.last_reports(p)), indent=2))
    score.build()
    gate((PROCESSED / "bank_quarter.parquet").exists(), "dashboard tables written", checks)


def step_validate_model(checks):
    import pandas as pd

    from sources import PROCESSED, REPORTS
    bt = json.loads((REPORTS / "score_backtest.json").read_text())
    auc = bt["crisis_2008_2012"]["risk_score"]["roc_auc"]
    m = GATES["model"]
    gate(auc >= m["crisis_2008_2012_auc_min"], f"crisis 2008-2012 risk score ROC AUC {auc} >= {m['crisis_2008_2012_auc_min']}", checks)
    auc22 = bt["2022_reports"]["risk_score"]["roc_auc"]
    gate(auc22 >= m["reports_2022_auc_min"], f"2022 reports risk score ROC AUC {auc22} >= {m['reports_2022_auc_min']}", checks)
    sev = json.loads((REPORTS / "severity.json").read_text())
    ch = sev["chosen"]
    gate(sev["held_out_2011_2023"][ch]["asset_weighted_mae"] < sev["held_out_2011_2023"]["median"]["asset_weighted_mae"],
         f"loss model ({ch}) beats the median baseline on held-out failures (asset-weighted)", checks)
    bq = pd.read_parquet(PROCESSED / "bank_quarter.parquet")
    gate(str(bq["report_date"].max())[:10] == m["last_scored_report"], f"scope: no report after {m['last_scored_report']} is scored", checks)
    survivors = bq[~bq["outcome"].str.startswith("Failed")]
    gate(survivors["bank"].str.fullmatch(r"Bank [A-Z2-7]{7}").all(), "every non-failed bank is a pseudonym", checks)
    gate(not bq["bq"].duplicated().any(), "no duplicate bank-quarter keys", checks)
    gate(bq["pd_1y"].between(0, 1).all() and bq["expected_loss_m"].dropna().ge(0).all(), "probabilities in [0,1], costs >= 0", checks)


def step_load(checks):
    import pandas as pd

    import load_sql
    from common import connect_sql
    from sources import PROCESSED
    load_sql.main_args(["--no-schema"])   # schema is applied at deploy time (infra/pipeline_up.sh)
    cur = connect_sql().cursor()
    for table, f in [("ews.bank_quarter", "bank_quarter"), ("ews.flag", "flags"), ("ews.kpi", "kpi_catalog"),
                     ("ews.passage", "passages")]:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        n, want = cur.fetchone()[0], len(pd.read_parquet(PROCESSED / f"{f}.parquet"))
        gate(n == want, f"{table}: {n:,} rows in SQL = {want:,} in the build", checks)


def step_publish(checks):
    import powerbi
    gid, did = powerbi.publish(recreate=os.environ.get("PBI_RECREATE") == "1")
    powerbi.report(dry_run=False)
    s = powerbi.session()
    r = s.post(f"{powerbi.API}/groups/{gid}/datasets/{did}/executeQueries",
               json={"queries": [{"query": 'EVALUATE ROW("n", CALCULATE(COUNTROWS(bank_quarter), bank_quarter[quarter] = "2022 Q4"))'}]})
    n = r.json()["results"][0]["tables"][0]["rows"][0]["[n]"] if r.ok else None
    gate(n and n > GATES["publish"]["min_banks_2022q4"], f"Power BI answers queries: {n} banks in 2022 Q4", checks)


STEPS = {"fetch": step_fetch, "validate_raw": step_validate_raw, "build": step_build,
         "validate_model": step_validate_model, "load": step_load, "publish": step_publish}


def log_run(step: str, status: str, seconds: float, checks: list, error: str | None) -> None:
    try:
        from common import connect_sql
        conn = connect_sql(retries=4, wait=15)
        cur = conn.cursor()
        cur.execute("""INSERT INTO ews.pipeline_log (run_id, step, status, seconds, checks_json, error)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    [os.environ.get("PIPELINE_RUN_ID", "local"), step, status, round(seconds, 1),
                     json.dumps(checks)[:4000], (error or "")[:2000]])
        conn.commit()
    except Exception as e:  # noqa: BLE001 - logging must never hide the step's own result
        print(f"(pipeline_log write failed: {e})", flush=True)


def main() -> int:
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step not in STEPS:
        print(f"usage: run_step.py {{{','.join(STEPS)}}}")
        return 2
    t0, checks, status, err = time.time(), [], "succeeded", None
    for d in SYNC.values():
        d.mkdir(parents=True, exist_ok=True)
    try:
        pull(NEEDS[step])
        STEPS[step](checks)
        if not all(c["ok"] for c in checks):
            raise GateFailed("; ".join(c["check"] for c in checks if not c["ok"]))
        push(MAKES[step])
    except GateFailed as e:
        status, err = "gate_failed", str(e)
    except Exception as e:  # noqa: BLE001
        status, err = "error", f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}"
    log_run(step, status, time.time() - t0, checks, err)
    print(f"STEP {step}: {status} in {time.time() - t0:.0f}s" + (f" -- {err[:500]}" if err else ""), flush=True)
    return 0 if status == "succeeded" else 1


if __name__ == "__main__":
    sys.exit(main())
