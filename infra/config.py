"""Turn config/<env>.yaml into Bicep parameters (the YAML is the single source; Bicep files hold no literals).

    python infra/config.py params app        # -> JSON for `az deployment group create -p @-`
    python infra/config.py params pipeline
    python infra/config.py get resource_group
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(env: str | None = None) -> dict:
    env = env or os.environ.get("EWS_ENV", "dev")
    text = (ROOT / "config" / f"{env}.yaml").read_text()

    def sub(m):
        if m.group(1) not in os.environ:
            raise SystemExit(f"config/{env}.yaml needs ${{{m.group(1)}}} in the environment (.env or shell)")
        return os.environ[m.group(1)]
    return yaml.safe_load(re.sub(r"\$\{(\w+)\}", sub, text))


def params(template: str) -> dict:
    c = load()
    p = {"tags": c["tags"]}
    if template == "app":
        p["dailyQuestions"] = c["app"]["daily_questions_per_user"]
    elif template == "pipeline":
        pc, b = c["pipeline"], c["budget"]
        p.update({"jobCpu": str(pc["cpu"]), "jobMemory": pc["memory"], "replicaTimeout": pc["replica_timeout_seconds"],
                  "replicaRetryLimit": pc["replica_retry_limit"], "schedule": pc["schedule"],
                  "budgetName": b["name"], "budgetAmount": b["monthly_usd"], "budgetThresholds": b["thresholds_pct"],
                  "budgetStartDate": b["start_date"]})
    return {k: {"value": v} for k, v in p.items()}


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "src"))
    from common import load_env
    load_env()
    if sys.argv[1] == "params":
        print(json.dumps({"$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#",
                          "contentVersion": "1.0.0.0", "parameters": params(sys.argv[2])}))
    elif sys.argv[1] == "get":
        v = load()
        for k in sys.argv[2].split("."):
            v = v[k]
        print(v)
