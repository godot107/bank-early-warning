# Azure deployment (optional, phase 8)

The research runs locally at $0. If it's deployed, Azure hosts a **historical** research report. There is
no live scoring (see SCOPE.md).

```
Container Apps job (manual or quarterly trigger)
   └─ fetch.py + panel.py + train.py
        ├─ Blob/ADLS: raw/ (API pulls), processed/ (panel, scores)   ← lifecycle rule to Cool
        └─ Azure SQL (free offer): research.* tables (aggregates, failed-bank event paths, metrics)
                └─ Power BI report: failure waves, event-time ratio paths, model vs 2008 vs 2023
```

- The data is small (about 700k bank-quarters × 40 columns, under 200 MB). No Spark or Databricks is
  needed, and saying so is part of the design argument.
- Follow the sibling project's patterns: resource group per environment, tags from
  `shared/TAGGING.md`, budgets, Entra-only auth, and person-specific values from the shell.
- Cost: the job runs for minutes, SQL is on the free offer, and storage costs cents. The trial ends early
  December 2026. Keep the spending limit on, don't upgrade to pay-as-you-go without the owner's OK, and
  tear down with the down script.
- Option: reuse the existing dev resource group and SQL server from the sibling project. It saves setup
  but couples the teardowns.

## As built (2026-11-24)

The owner chose to reuse the sibling project's dev resource group. The data and the agent share its free-offer
SQL database (schema `ews`) and its Foundry project. The chat page has its own Function App on Flex Consumption,
which scales to zero, plus storage and App Insights, all tagged `project=bank-early-warning`. Sign-in is Entra ID,
with 30 questions per person per day. `infra/down.sh` removes only this project's pieces. Measured cost: the
10-question eval costs about $0.03, and the SQL load and Power BI push are within free tiers.

## Web search: not used (decision 2026-11-24)

Grounding with Bing for the chat agent was tried. Azure refused it on the free-trial subscription ("SkuNotEligible: The
SKU G1 can only be added to pay-as-you-go subscriptions"). The owner chose to skip web search. The agent answers only
from the study data and the guidance library, so every quote and figure stays checkable against a source. Perplexity
was also considered and set aside: web answers are written after the failures (look-ahead) and aren't primary sources.

## Orchestrated rebuild (2026-11-24)

`infra/pipeline.bicep` deploys Azure Data Factory `adf-ews-*` with two pipelines. `ews_rebuild` runs the steps in
order, and `ews_run_step` runs one step: start the Container Apps job, poll until it ends, Fail if it didn't
succeed. It also deploys the job `job-ews-*` with one image, `pipeline/run_step.py <step>`, a user-assigned
identity, and one automatic retry; a registry `acrews*`; a failed-run email alert; and a monthly budget filtered on
`project=bank-early-warning`. Data lives in the blob container `pipeline` (raw/processed/reports), the pseudonym
key in Key Vault (`ews-pseudonym-key`), and step results in `ews.pipeline_log`. The job identity can write only to
the `ews` schema (`sql/003_pipeline_access.sql`). Tested so far: the failure path, where a gate failure stops the
run with a readable message and logs to SQL.

Costs that can't be tagged: compute for the shared `loandesk` database (free offer) and Foundry model tokens on the
shared account. They're small, and they're attributed through `ews.pipeline_log` and the agent's per-answer cost.

**First full cloud run, 2026-11-24 (run 26e471e3):** fetch (28 s), validate_raw (6/6 gates), build (17 min on 2 vCPU),
validate_model (7/7), load (4/4: SQL counts match the build). All passed, with Power BI publishing off until the job
identity has workspace access. The run before it showed the failure path working for real: the load step hit a SQL
permission error, the job retried once, and Data Factory stopped with a message pointing to ews.pipeline_log. The
fix was to apply schema changes at deploy time as the operator, so the job identity only loads data.
