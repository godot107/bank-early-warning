#!/usr/bin/env bash
# Package and deploy the chat page to the Function App (remote build), then smoke-test sign-in -> app -> agent -> SQL.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
: "${EWS_APP_NAME:?run infra/up.sh first}"
BUILD=$(mktemp -d)
cp app/function_app.py app/conversation.py app/host.json app/requirements.txt "$BUILD"/
cp -r app/static "$BUILD"/static
cp src/agent.py src/common.py "$BUILD"/
(cd "$BUILD" && zip -qr app.zip .)
az functionapp deployment source config-zip -g "$RG" -n "$EWS_APP_NAME" --src "$BUILD/app.zip" \
  --build-remote true --timeout 420 -o none || echo "(CLI wait ended; checking the app directly)"
for _ in $(seq 1 30); do
  [[ "$(curl -s -o /dev/null -w '%{http_code}' "${EWS_APP_URL}/api/health")" == "401" ]] && break
  sleep 10
done
rm -rf "$BUILD"
TOKEN=$(az account get-access-token --resource "api://${EWS_CLIENT_ID}" --query accessToken -o tsv)
BODY=$(mktemp)
CODE=$(curl -s -m 240 -o "$BODY" -w '%{http_code}' -H "Authorization: Bearer ${TOKEN}" -H "Content-Type: application/json" \
       -X POST "${EWS_APP_URL}/api/ask" -d '{"question":"How many banks were in the Critical tier in 2008 Q4?"}')
if [[ "$CODE" == "200" ]]; then echo "smoke test: /api/ask 200"; else
  echo "smoke test failed: $CODE $(head -c 300 "$BODY")"; rm -f "$BODY"; exit 1; fi
rm -f "$BODY"
echo "deployed -> ${EWS_APP_URL}/analyst"
