"""Azure Data Factory pipelines for the validated rebuild, as code (deployed with the ARM REST API via az rest).

    .venv/bin/python pipeline/adf.py export                 # write pipeline/adf/*.json (deployed by infra/pipeline.bicep)
    .venv/bin/python pipeline/adf.py run [--no-publish]     # trigger ews_rebuild and follow it to the end
    .venv/bin/python pipeline/adf.py status                 # last 5 runs + their step log (ews.pipeline_log)

ews_run_step (child, one step):
    Start job (Web, managed identity, ARM 'jobs/start' with the step as the container arg; 2 retries)
      -> Until the execution is no longer Running (Wait 30 s -> Get status -> Set status), 90-minute timeout
      -> If status != Succeeded: Fail ("StepFailed": step, status, where to look)
ews_rebuild (parent): fetch -> validate_raw -> build -> validate_model -> load -> [if publish_powerbi] publish.
Each arrow is "on success": a failed step or quality gate stops the run, so nothing downstream (SQL, Power BI) is
touched with bad data; the failed run fires the email alert (infra/pipeline.bicep). Steps are pipeline/run_step.py.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from common import load_env  # noqa: E402

import yaml  # noqa: E402

API = "2018-06-01"
JOB_API = "2024-03-01"
PIPE_CFG = yaml.safe_load((ROOT / "config" / "pipeline.yaml").read_text())
STEPS = PIPE_CFG["steps"]
CHILD, PARENT = "ews_run_step", "ews_rebuild"
OUT = ROOT / "pipeline" / "adf"


def env_cfg() -> dict:
    sys.path.insert(0, str(ROOT / "infra"))
    import config
    return config.load()["pipeline"]


def expr(v: str) -> dict:
    return {"value": v, "type": "Expression"}


def child() -> dict:
    """job_id, image and env_json have no defaults here: infra/pipeline.bicep supplies them at deploy time."""
    cfg = env_cfg()
    body = ("@json(concat('{\"containers\":[{\"name\":\"pipeline\",\"image\":\"', pipeline().parameters.image, "
            "'\",\"args\":[\"', pipeline().parameters.step, '\"],\"env\":', "
            "replace(pipeline().parameters.env_json, '__RUN_ID__', pipeline().parameters.run_id), "
            "',\"resources\":{\"cpu\":', pipeline().parameters.cpu, ',\"memory\":\"', pipeline().parameters.memory, "
            "'\"}}]}'))")
    msi = {"type": "MSI", "resource": "https://management.azure.com/"}
    get_status = {
        "name": "Get status", "type": "WebActivity",
        "policy": {"timeout": "0.00:02:00", "retry": 3, "retryIntervalInSeconds": 20},
        "typeProperties": {"method": "GET", "authentication": msi,
                           "url": expr("@concat('https://management.azure.com', pipeline().parameters.job_id, "
                                       f"'/executions/', variables('execution'), '?api-version={JOB_API}')")}}
    done = ("@not(or(equals(variables('status'), 'Running'), or(equals(variables('status'), 'Processing'), "
            "equals(variables('status'), 'Unknown'))))")
    return {"properties": {
        "description": "Run one rebuild step (pipeline/run_step.py <step>) as a Container Apps job execution and wait for it.",
        "parameters": {"step": {"type": "String"}, "run_id": {"type": "String", "defaultValue": "manual"},
                       "job_id": {"type": "String"}, "image": {"type": "String"}, "env_json": {"type": "String"},
                       "cpu": {"type": "String", "defaultValue": str(cfg["cpu"])},
                       "memory": {"type": "String", "defaultValue": cfg["memory"]}},
        "variables": {"execution": {"type": "String"}, "status": {"type": "String", "defaultValue": "Running"},
                      "polled": {"type": "String"}},
        "activities": [
            {"name": "Start job", "type": "WebActivity",
             "policy": {"timeout": "0.00:05:00", "retry": 2, "retryIntervalInSeconds": 30},
             "typeProperties": {"method": "POST", "authentication": msi, "disableAsyncPattern": True,
                                "url": expr("@concat('https://management.azure.com', pipeline().parameters.job_id, "
                                            f"'/start?api-version={JOB_API}')"),
                                "body": expr(body)}},
            {"name": "Remember execution", "type": "SetVariable",
             "dependsOn": [{"activity": "Start job", "dependencyConditions": ["Succeeded"]}],
             "typeProperties": {"variableName": "execution", "value": expr("@activity('Start job').output.name")}},
            {"name": "Wait for step", "type": "Until",
             "dependsOn": [{"activity": "Remember execution", "dependencyConditions": ["Succeeded"]}],
             "typeProperties": {"expression": expr(done), "timeout": cfg["step_timeout"], "activities": [
                 {"name": "Wait between polls", "type": "Wait", "typeProperties": {"waitTimeInSeconds": cfg["poll_seconds"]}},
                 {**get_status, "dependsOn": [{"activity": "Wait between polls", "dependencyConditions": ["Succeeded"]}]},
                 {"name": "Set polled", "type": "SetVariable",
                  "dependsOn": [{"activity": "Get status", "dependencyConditions": ["Succeeded"]}],
                  "typeProperties": {"variableName": "polled",
                                     "value": expr("@coalesce(activity('Get status').output.properties.status, 'Unknown')")}},
                 {"name": "Set status", "type": "SetVariable",
                  "dependsOn": [{"activity": "Set polled", "dependencyConditions": ["Succeeded"]}],
                  "typeProperties": {"variableName": "status", "value": expr("@variables('polled')")}}]}},
            {"name": "Check step result", "type": "IfCondition",
             "dependsOn": [{"activity": "Wait for step", "dependencyConditions": ["Succeeded"]}],
             "typeProperties": {"expression": expr("@equals(variables('status'), 'Succeeded')"),
                                "ifFalseActivities": [{"name": "Fail step", "type": "Fail", "typeProperties": {
                                    "message": expr("@concat('Step ', pipeline().parameters.step, ' ended ', "
                                                    "variables('status'), ' (job execution ', variables('execution'), "
                                                    "'). Quality gate or error: see ews.pipeline_log where run_id = ', "
                                                    "pipeline().parameters.run_id)"),
                                    "errorCode": "StepFailed"}}]}},
        ]}}


def parent() -> dict:
    acts, prev = [], None
    for s in STEPS:
        a = {"name": f"Step {s}", "type": "ExecutePipeline",
             "typeProperties": {"pipeline": {"referenceName": CHILD, "type": "PipelineReference"}, "waitOnCompletion": True,
                                "parameters": {"step": s, "run_id": expr("@pipeline().RunId")}}}
        if s == "publish":
            a = {"name": "Publish to Power BI if enabled", "type": "IfCondition",
                 "typeProperties": {"expression": expr("@pipeline().parameters.publish_powerbi"), "ifTrueActivities": [a]}}
        if prev:
            a["dependsOn"] = [{"activity": prev, "dependencyConditions": ["Succeeded"]}]
        acts.append(a)
        prev = a["name"]
    return {"properties": {
        "description": "Validated rebuild of the bank early-warning study: FDIC data -> grounding gates -> models -> "
                       "model gates -> Azure SQL -> Power BI. Any failed step or gate stops the run (and emails).",
        "parameters": {"publish_powerbi": {"type": "Bool", "defaultValue": PIPE_CFG["publish_powerbi_default"]}},
        "activities": acts}}


def _az(method: str, url: str, body: dict | None = None) -> dict:
    cmd = ["az", "rest", "--method", method, "--url", url]
    if body is not None:
        cmd += ["--body", json.dumps(body)]
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(out.stderr[-1500:])
    return json.loads(out.stdout) if out.stdout.strip() else {}


def _factory() -> str:
    sub = subprocess.run(["az", "account", "show", "--query", "id", "-o", "tsv"], capture_output=True, text=True).stdout.strip()
    return (f"https://management.azure.com/subscriptions/{sub}/resourceGroups/{os.environ['RG']}"
            f"/providers/Microsoft.DataFactory/factories/{os.environ['EWS_FACTORY']}")


def export() -> None:
    OUT.mkdir(exist_ok=True)
    for name, body in {CHILD: child(), PARENT: parent()}.items():
        (OUT / f"{name}.json").write_text(json.dumps(body, indent=2) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}/{CHILD}.json and {PARENT}.json")


def run(publish: bool) -> int:
    f = _factory()
    rid = _az("post", f"{f}/pipelines/{PARENT}/createRun?api-version={API}", {"publish_powerbi": publish})["runId"]
    print(f"run {rid} started", flush=True)
    status = "InProgress"
    while status in ("Queued", "InProgress", "Canceling"):
        time.sleep(30)
        r = _az("get", f"{f}/pipelineruns/{rid}?api-version={API}")
        status = r.get("status")
        print(f"  {time.strftime('%H:%M:%S')} {status}", flush=True)
    print(f"run {rid}: {status} {r.get('message', '')[:500]}")
    return 0 if status == "Succeeded" else 1


def status() -> None:
    from common import connect_sql
    cur = connect_sql().cursor()
    cur.execute("""SELECT TOP 30 run_id, step, status, seconds, error, logged_at FROM ews.pipeline_log
                   ORDER BY log_id DESC""")
    for r in cur.fetchall():
        print(r[5], r[0][:8], f"{r[1]:15}", f"{r[2]:12}", r[3], (r[4] or "")[:120])


if __name__ == "__main__":
    load_env()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "export":
        export()
    elif cmd == "run":
        sys.exit(run(publish="--no-publish" not in sys.argv))
    else:
        status()
