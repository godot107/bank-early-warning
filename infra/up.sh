#!/usr/bin/env bash
# Deploy the chat page (infra/app.bicep) into the sibling project's dev resource group and write its outputs to .env.
#   infra/up.sh [--what-if]
# Order on a fresh setup: infra/auth.sh -> infra/up.sh -> src/agent.py create -> infra/up.sh (passes the agent id)
#   -> infra/auth.sh (adds the redirect URI) -> tools/run_sql.py sql/002_app_access.sql -> app/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
: "${EWS_CLIENT_ID:?run infra/auth.sh first}"
FOUNDRY=$(az cognitiveservices account list -g "$RG" --query "[?kind=='AIServices'].name | [0]" -o tsv)
LOGWS=$(az monitor log-analytics workspace list -g "$RG" --query "[0].name" -o tsv)
CFG=$(mktemp); .venv/bin/python infra/config.py params app > "$CFG"     # tags + sizes from config/dev.yaml
PARAMS=(@"$CFG" foundryName="$FOUNDRY" logWorkspaceName="$LOGWS" sqlServerFqdn="$SQL_SERVER" sqlDatabase="$SQL_DATABASE"
        appClientId="$EWS_CLIENT_ID" agentId="${EWS_AGENT_ID:-}" reportUrl="${EWS_REPORT_URL:-}")
if [[ "${1:-}" == "--what-if" ]]; then
  az deployment group what-if -g "$RG" -n ews-app -f infra/app.bicep -p "${PARAMS[@]}"; exit 0
fi
az deployment group create -g "$RG" -n ews-app -f infra/app.bicep -p "${PARAMS[@]}" -o none
OUT=$(az deployment group show -g "$RG" -n ews-app --query properties.outputs -o json)
python3 - "$OUT" <<'PY'
import json, re, sys
o = json.loads(sys.argv[1])
new = {"EWS_" + re.sub(r"(?<!^)(?=[A-Z])", "_", k).upper(): v["value"] for k, v in o.items()}
lines = [l for l in open(".env").read().splitlines() if l.split("=", 1)[0] not in new]
open(".env", "w").write("\n".join(lines + [f"{k}={v}" for k, v in new.items()]) + "\n")
print("\n".join(f"{k}={v}" for k, v in new.items()))
PY
