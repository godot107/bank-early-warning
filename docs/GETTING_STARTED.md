# Getting started

There are two ways to run this:

1. **Locally (free, about 30 minutes):** reproduce the research (data, models, backtests, forward test, notebook) on
   any machine with Python. No cloud account needed.
2. **On Azure (about $1–3 a day while deployed):** the Power BI dashboard, the chat analyst, and the Data Factory
   rebuild with quality gates.

Everything uses public data from the FDIC and FRED, and nothing needs an API key.

## 1. Run the research locally

**Needs:** Python 3.12, about 1 GB of disk, and internet access to `api.fdic.gov`.

```bash
git clone <this repo> && cd bank-early-warning
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

.venv/bin/python src/fetch.py        # FDIC Call Reports 2001-2023 + failures + FRED -> data/raw (~10 min, cached)
.venv/bin/python src/panel.py        # 28 ratios + as-of labels -> data/processed/panel.parquet
.venv/bin/python src/train.py        # walk-forward backtest, 2023 case study, leaky contrast -> reports/RESULTS.md
.venv/bin/python src/severity.py     # loss-rate model (cost to the insurance fund if a bank failed) -> reports/severity.json
.venv/bin/python src/score.py        # dashboard scores, tiers, red flags, calibration -> data/processed (~15 min)
.venv/bin/python src/forward.py fetch && .venv/bin/python src/forward.py run   # 2024-2026 forward test -> reports/FORWARD.md
.venv/bin/pytest -q tests            # unit tests (labels, splits, flags, links, security)
.venv/bin/python tools/build_notebook.py   # executed walkthrough -> notebooks/eda.ipynb
```

`score.py` needs a pseudonym key. It creates one in `private/pseudonym.key` on the first run. Keep that file private:
it's what maps surviving banks to their pseudonyms.

**What to read first:** `reports/RESULTS.md` (the backtest), `reports/FORWARD.md` (the pre-registered forward test),
and `notebooks/eda.ipynb` (charts with plain-language notes).

## 2. Deploy on Azure

### What you need

- An Azure subscription where you can create resources and role assignments (Owner, or Contributor plus Role Based
  Access Control Administrator), and the `az` CLI signed in.
- **Shared base resources in one resource group.** This project was built inside an existing one, so it reuses:
  - an Azure SQL server and database with an Entra admin (you), on the free offer;
  - an Azure AI Foundry account and project with a `gpt-4.1-mini` deployment;
  - a Log Analytics workspace, a Key Vault, and a Monitor action group (the email that gets alerts).

  A standalone `base.bicep` for these is on the roadmap.
- **Power BI:** a workspace (the scripts create `bank-early-warning`) and a separate `az login` profile for Power BI
  (`AZURE_CONFIG_DIR=~/.azure-powerbi az login --allow-no-subscriptions --tenant <tenant-id>`).
- **Docker,** to build the pipeline image.
- `pip install -r requirements-azure.txt`.

### Configure

`.env` is gitignored and holds the deployment's names. Set these yourself; the scripts write the rest
(`EWS_*`):

```bash
RG=<resource group>
SQL_SERVER=<server>.database.windows.net
SQL_DATABASE=<database>
FOUNDRY_PROJECT_ENDPOINT=https://<account>.services.ai.azure.com/api/projects/<project>
OWNER_TAG=<your alias for the owner tag>
```

`config/dev.yaml` holds everything else: region, FinOps tags, the monthly budget and its alert thresholds, the
chat's daily question cap, and the pipeline job's size, timeout, retry and schedule. `config/pipeline.yaml` holds the
step order and every quality-gate threshold. The Bicep files contain no literal names or tags; they read the YAML
through `infra/config.py`.

### Deploy, in order

```bash
infra/auth.sh                                    # Entra app for chat sign-in -> EWS_CLIENT_ID
infra/up.sh                                      # Function App, storage, App Insights (infra/app.bicep)
.venv/bin/python src/agent.py create             # Foundry agent -> EWS_AGENT_ID
infra/up.sh && infra/auth.sh                     # pass the agent id; add the sign-in redirect URI
.venv/bin/python tools/run_sql.py sql/002_app_access.sql   # chat identity: SELECT on schema ews only
.venv/bin/python src/load_sql.py                 # schema + data -> Azure SQL
(cd src && ../.venv/bin/python powerbi.py publish --recreate && ../.venv/bin/python powerbi.py report)
# put the report URL in .env as EWS_REPORT_URL (chat links), then:
infra/up.sh && app/deploy.sh                     # chat page, with a smoke test through sign-in -> agent -> SQL
.venv/bin/python tools/ask_eval.py               # 17-question evaluation (~$0.05)

infra/pipeline_up.sh                             # Data Factory + Container Apps job + registry + alert + budget
.venv/bin/python pipeline/adf.py run --no-publish   # full rebuild with gates (~25 min); `status` shows the log
```

**For the pipeline to publish to Power BI** (optional), a Fabric or Power BI admin does two things:
1. In the Admin portal, under Tenant settings → Developer settings, turn on **Service principals can call Fabric
   public APIs**, limited to a security group that contains the pipeline identity `id-ews-pipeline-*`.
2. Add that identity to the workspace as **Member**.

Then run `pipeline/adf.py run` without `--no-publish`.

The pipeline also needs the pseudonym key in Key Vault, so cloud runs give every surviving bank the same pseudonym
as your local runs:
`az keyvault secret set --vault-name <kv> -n ews-pseudonym-key --file private/pseudonym.key -o none`.

### Run it

- **Dashboard:** in the Power BI workspace, open the report "Bank Early Warning". The Bank detail page opens from
  any link in the chat or in the Top 5 tables.
- **Chat:** `https://<function app>/analyst` (sign in with Entra ID).
- **Rebuild:** `pipeline/adf.py run`, either on demand or by setting `pipeline.schedule: monthly` in `config/dev.yaml`.
  The trigger deploys stopped; start it with `az datafactory trigger start`.

### Costs

These were measured on a pay-as-you-go-priced trial:

| Item | Cost |
|---|---|
| Container Registry Basic | about $0.17/day |
| Function App, Container Apps job, Data Factory | near zero when idle; a full rebuild is about 100 Data Factory activity runs plus 25 minutes of 2 vCPU |
| Chat answer (gpt-4.1-mini) | about $0.002 |
| Azure SQL | the free offer |

The $15 monthly budget alerts at 50, 80 and 100%, and on forecast.

### Tear down

`infra/down.sh` deletes only resources tagged `project=bank-early-warning`, plus the agent and the Entra app. It
leaves the shared base resources alone. Delete the Power BI workspace by hand.
