# bank-early-warning

Historical research: could public quarterly bank reports (FDIC Call Report data) have warned of bank
failures within a year, using only information available at the time? The project tests this on the
2008–2012 credit-driven failures and on the 2023 rate- and run-driven failures. It's a sibling of
../failed-bank-docai, covering the stage before a bank fails.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python src/fetch.py          # FDIC financials 2001Q1-2023Q4 + failures + FRED -> data/raw (skip if cached)
.venv/bin/python src/panel.py          # features + as-of labels -> data/processed/panel.parquet
.venv/bin/python src/train.py          # walk-forward + 2023 case + leaky contrast -> reports/RESULTS.md, results.json
.venv/bin/pytest -q tests
tools/neutral_check.sh                 # before every commit (term list in private/, untracked)

# Dashboard + analyst chat (docs/DASHBOARD.md)
.venv/bin/python src/score.py          # risk score, tiers, reasons, red flags, what-if inputs -> data/processed
.venv/bin/python src/guidance.py       # FDIC/interagency/OIG/research docs -> passages (pypdf, free)
.venv/bin/python src/load_sql.py       # -> Azure SQL schema ews (shared loandesk DB of ../failed-bank-docai)
cd src && ../.venv/bin/python powerbi.py publish [--recreate] && ../.venv/bin/python powerbi.py report; cd ..
.venv/bin/python src/agent.py create   # Foundry agent bank-risk-analyst (EWS_AGENT_ID -> .env)
app/deploy.sh                          # chat page func-ews-* /analyst (+ smoke test)
.venv/bin/python tools/ask_eval.py     # 10-question eval (~$0.03)
# one-time Azure: infra/auth.sh -> infra/up.sh -> agent create -> infra/up.sh -> infra/auth.sh (redirect)
#   -> tools/run_sql.py sql/002_app_access.sql -> app/deploy.sh.  Teardown: infra/down.sh (this project only)
```

# Orchestrated rebuild (Azure Data Factory -> Container Apps job), config in config/*.yaml
infra/pipeline_up.sh                   # export pipeline/adf/*.json, build+push image, deploy infra/pipeline.bicep (ADF + job + budget)
.venv/bin/python pipeline/adf.py run [--no-publish]   # trigger ews_rebuild and follow it; `status` shows ews.pipeline_log
EWS_LOCAL=1 .venv/bin/python pipeline/run_step.py <step>   # same steps + gates locally (fetch|validate_raw|build|validate_model|load|publish)

## Decisions / constraints

- **Config is YAML**: `config/dev.yaml` (names, sizes, schedule, budget, FinOps tags -> Bicep params via
  infra/config.py; Bicep files hold no tag literals; owner from ${OWNER_TAG}) and `config/pipeline.yaml` (steps, gates).
- **FinOps** (shared/TAGGING.md Azure section): every resource = shared tags + component (app | pipeline | finops);
  monthly budget `budget-bank-early-warning-dev` filtered on tag project, alerts via the RG's action group.
- **Pipeline gates** stop a rebuild before SQL/Power BI: FDIC failed-bank-list reconciliation, quarter sizes,
  AUC floors, loss model beats median, scope (no report after 2022-12-31), pseudonyms, SQL counts. Data Factory
  owns order/polling/failure (Fail activity + email alert); the job retries a failed step once.
- Models: pd_1y = Platt on the model's own last-3-years out-of-sample record (chosen on 2005-2012); loss rate =
  ridge (chosen LOYO on <=2010); no loss estimate beyond the largest known failure; inputs clamped to training range.
- Web search (Bing grounding) NOT used: refused on the free trial; owner chose to skip (docs/AZURE.md).

- **Scope ends 2023** (docs/SCOPE.md). Never score or publish anything after 2023 data, with one pre-registered
  exception: the forward test (`src/forward.py fetch|run`, docs/FORWARD_TEST.md). It uses reports 2023Q4–2025Q3
  with closed outcome windows and a model frozen at the end of 2023, and publishes only totals plus named failed
  banks. Its data stays in data/raw/forward, and none of it goes to SQL, Power BI or the chat. The FDIC API
  failures table lags the published bank list, so recent closings are merged from data/raw/fdic_list/banklist.csv.
  Addendum `src/forward_post.py fetch|run` (data/raw/forward_post, reports/FORWARD_POST.md): closings AFTER the
  outcome cutoff, scored with the same frozen model on every report public before the closing (incl. post-2025Q3);
  named failed banks only, no metrics, never merged into the pre-registered numbers.
  Enforcement study `src/enforcement.py fetch|run` (docs/ENFORCEMENT_SCOPE.md, reports/ENFORCEMENT.md): OCC (JSON
  API) + OTS (xlsx) actions joined by CHARTER / DOCKET; universe = BKCLASS N/SB/SL; features as-of public date
  (issue + 60 days). Research only: never to SQL/Power BI/chat (a public order flag could unmask pseudonyms).
  Remediation playbook `src/remediation.py` (reports/REMEDIATION.md): first Critical entry per bank vs a year later;
  catalog steps taken + outcomes by situation; aggregates only (no pseudonyms/CERTs; tested). Descriptive, not causal. **Name failed banks
  only.** The panel has no names, and false positives are never named.
- Labels are as-of: report date + 45-day lag, then a 365-day window. Train only on rows whose window
  closed before the test rows were public (`src/split.py`). The random split is a leaky contrast only.
- Model settings are fixed in `src/train.py` and not tuned on test years. The predictions written before
  running are in docs/PLAN.md.
- Single sources of truth: `src/sources.py` (URLs, fields, scope dates, label constants) and
  `src/panel.py` (feature lists).
- Public framing is neutral: personal research, with agencies named only as data sources. Pass
  `tools/neutral_check.sh` before committing.
- PUBLIC on GitHub since 2026-11-25: github.com/godot107/bank-early-warning (main only; a local backup/pre-history-scrub branch holds pre-scrub history, never push it). Run tools/neutral_check.sh and the deployment-id scan before every push.
- Azure (2026-11-24): lives in the sibling's `rg-failed-bank-docai-dev` (owner's choice): schema `ews` in its free-offer
  `loandesk` DB, agent in its Foundry project `loan-desk` (gpt-4.1-mini), own Function App `func-ews-*` + storage
  (tag project=bank-early-warning), Entra app `ews-bank-risk-analyst`. Power BI workspace `bank-early-warning`
  (push dataset "Bank Early Warning"; publish = refresh). Trial ends 12/5: spending limit stays ON.
- Dashboard naming rule: failed banks named; all others pseudonyms from a keyed hash (private/pseudonym.key); no
  CERT for them leaves src/score.py. The agent refuses to unmask and never names a bank as likely to fail today.
- Indicators/remediation: src/kpis.py (thresholds + sources) is the single source; docs/INDICATORS.md is generated.
- HTTP User-Agent = project name + contact@willieman.com.
