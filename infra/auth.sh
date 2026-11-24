#!/usr/bin/env bash
# Entra app registration for the chat page's sign-in (App Service Authentication). Single-tenant, ID-token sign-in,
# no client secret. Exposes api://<appId> (user_impersonation) and pre-authorizes the Azure CLI so the deploy smoke
# test can get a token without a browser. Tenant-level object: infra/down.sh removes it.
#   infra/auth.sh          create or update; writes EWS_CLIENT_ID to .env
#   infra/auth.sh delete   remove it
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
NAME=ews-bank-risk-analyst
AZ_CLI=04b07795-8ddb-461a-bbee-02f9e1bf7b46   # Microsoft Azure CLI (first-party public client)
APP_ID=$(az ad app list --display-name "$NAME" --query "[0].appId" -o tsv)
if [[ "${1:-}" == "delete" ]]; then
  [[ -n "$APP_ID" ]] && az ad app delete --id "$APP_ID" && echo "deleted $NAME ($APP_ID)"
  sed -i '/^EWS_CLIENT_ID=/d' .env
  exit 0
fi
HOST=${EWS_APP_URL:-}; HOST=${HOST#https://}
REDIRECT=()
[[ -n "${EWS_APP_URL:-}" ]] && REDIRECT=(--web-redirect-uris "https://${HOST}/.auth/login/aad/callback")
if [[ -z "$APP_ID" ]]; then
  APP_ID=$(az ad app create --display-name "$NAME" --sign-in-audience AzureADMyOrg --enable-id-token-issuance true \
           "${REDIRECT[@]}" --query appId -o tsv)
  echo "created $NAME: $APP_ID"
fi
OBJ=$(az ad app show --id "$APP_ID" --query id -o tsv)
SCOPE_ID=$(az ad app show --id "$APP_ID" --query "api.oauth2PermissionScopes[0].id" -o tsv)
SCOPE_ID=${SCOPE_ID:-$(python3 -c 'import uuid; print(uuid.uuid4())')}
BODY=$(python3 - "$APP_ID" "$SCOPE_ID" "$AZ_CLI" <<'PY'
import json, sys
app, scope, cli = sys.argv[1:]
print(json.dumps({"identifierUris": [f"api://{app}"], "tags": ["project=bank-early-warning", "environment=dev", "managed-by=script"],
  "api": {"requestedAccessTokenVersion": 2,
          "oauth2PermissionScopes": [{"id": scope, "value": "user_impersonation", "type": "User", "isEnabled": True,
             "adminConsentDisplayName": "Use Bank Risk Analyst", "adminConsentDescription": "Ask Bank Risk Analyst questions",
             "userConsentDisplayName": "Use Bank Risk Analyst", "userConsentDescription": "Ask Bank Risk Analyst questions"}],
          "preAuthorizedApplications": [{"appId": cli, "delegatedPermissionIds": [scope]}]}}))
PY
)
FIRST=$(python3 -c 'import json,sys; b=json.loads(sys.argv[1]); b["api"]["preAuthorizedApplications"]=[]; print(json.dumps(b))' "$BODY")
az rest --method patch --url "https://graph.microsoft.com/v1.0/applications/${OBJ}" --body "$FIRST" -o none
az rest --method patch --url "https://graph.microsoft.com/v1.0/applications/${OBJ}" --body "$BODY" -o none
[[ ${#REDIRECT[@]} -gt 0 ]] && az ad app update --id "$APP_ID" "${REDIRECT[@]}"
az ad sp show --id "$APP_ID" -o none 2>/dev/null || az ad sp create --id "$APP_ID" -o none
sed -i '/^EWS_CLIENT_ID=/d' .env && echo "EWS_CLIENT_ID=${APP_ID}" >> .env
echo "EWS_CLIENT_ID=${APP_ID} -> .env"
