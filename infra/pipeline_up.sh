#!/usr/bin/env bash
# Deploy the Data Factory + Container Apps job rebuild (infra/pipeline.bicep), build/push the image, then the
# Data Factory pipelines (exported by pipeline/adf.py, deployed by the Bicep). Re-run after code changes (new image tag).
#   infra/pipeline_up.sh            full: infra -> image -> job -> pipelines
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
LOGWS=$(az monitor log-analytics workspace list -g "$RG" --query "[0].name" -o tsv)
KV=$(az keyvault list -g "$RG" --query "[0].name" -o tsv)
AG=$(az monitor action-group list -g "$RG" --query "[0].name" -o tsv)
.venv/bin/python pipeline/adf.py export                                   # pipeline/adf/*.json, loaded by the Bicep
CFG=$(mktemp); .venv/bin/python infra/config.py params pipeline > "$CFG"  # tags, sizes, schedule, budget (config/dev.yaml)
P=(@"$CFG" logWorkspaceName="$LOGWS" storageAccountName="$EWS_APP_STORAGE_ACCOUNT" keyVaultName="$KV" sqlServerFqdn="$SQL_SERVER"
   sqlDatabase="$SQL_DATABASE" actionGroupName="$AG" chatUrl="${EWS_APP_URL:-}")
deploy() { az deployment group create -g "$RG" -n ews-pipeline -f infra/pipeline.bicep -p "${P[@]}" "$@" \
             --query properties.outputs -o json; }
OUT=$(deploy image="")
ACR=$(echo "$OUT" | python3 -c 'import json,sys; print(json.load(sys.stdin)["acrName"]["value"])')
LOGIN=$(echo "$OUT" | python3 -c 'import json,sys; print(json.load(sys.stdin)["acrLoginServer"]["value"])')
TAG=$(git rev-parse --short HEAD)$( [[ -n "$(git status --porcelain src pipeline sql)" ]] && echo "-dirty$(date +%s)" )
IMAGE="$LOGIN/ews-pipeline:$TAG"
az acr login -n "$ACR" >/dev/null
docker build -q -f pipeline/Dockerfile -t "$IMAGE" . >/dev/null
docker push -q "$IMAGE" >/dev/null
echo "pushed $IMAGE"
OUT=$(deploy image="$IMAGE")
python3 - "$OUT" "$IMAGE" <<'PY'
import json, sys
o = json.loads(sys.argv[1])
new = {"EWS_PIPELINE_JOB_ID": o["jobId"]["value"], "EWS_PIPELINE_JOB": o["jobName"]["value"],
       "EWS_FACTORY": o["factoryName"]["value"], "EWS_PIPELINE_IMAGE": sys.argv[2],
       "EWS_PIPELINE_IDENTITY": o["identityName"]["value"]}
lines = [l for l in open(".env").read().splitlines() if l.split("=", 1)[0] not in new]
open(".env", "w").write("\n".join(lines + [f"{k}={v}" for k, v in new.items()]) + "\n")
print("\n".join(f"{k}={v}" for k, v in new.items()))
PY
echo "pipelines ews_rebuild + ews_run_step deployed with the factory (Bicep)"
.venv/bin/python src/load_sql.py --schema && echo "SQL schema ews applied (operator identity)"
.venv/bin/python tools/run_sql.py sql/003_pipeline_access.sql
