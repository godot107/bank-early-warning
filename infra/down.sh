#!/usr/bin/env bash
# Remove ONLY this project's Azure pieces from the shared dev resource group (asks first):
# chat Function App + plan + storage + App Insights, the Foundry agent, the Entra app registration, the ews schema.
# The resource group itself belongs to the sibling project (its infra/down.sh deletes everything).
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
read -r -p "Delete bank-early-warning resources in $RG? [y/N] " ok; [[ "$ok" == "y" ]] || exit 1
for id in $(az resource list -g "$RG" --tag project=bank-early-warning --query "[].id" -o tsv); do
  az resource delete --ids "$id" -o none && echo "deleted $id"
done
.venv/bin/python - <<'PY'
import sys; sys.path.insert(0, "src")
from common import load_env; load_env()
import agent
cli = agent.agents_client()
for a in cli.list_agents():
    if a.name == agent.AGENT_NAME:
        cli.delete_agent(a.id); print("deleted agent", a.id)
PY
infra/auth.sh delete || true
echo "SQL schema ews left in place (drop with: DROP TABLE ews.*; DROP SCHEMA ews) - the sibling database is shared."
