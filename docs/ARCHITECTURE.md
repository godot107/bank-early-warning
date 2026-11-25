# Architecture

Three views: the system, the rebuild pipeline with its quality gates, and the path of a chat answer. Each diagram
is generated from a YAML spec in [`diagrams/`](diagrams/) (`shared/archdiagram`, Pillow only) and has a text version
under it.

## System

![System architecture](img/architecture.png)

<details><summary>Text version</summary>

```mermaid
flowchart TB
  fdic[FDIC BankFind API] --> adf[Data Factory]
  list[FDIC failed bank list] --> job
  docs[Guidance library] --> job
  adf -->|start + poll| job[Container Apps job]
  acr[Container Registry] -.image.-> job
  kv[Key Vault: pseudonym key] -.-> job
  job --> blob[Blob cache]
  job -->|bulk load| sql[(Azure SQL, schema ews)]
  sql -->|publish| pbi[Power BI: dashboard + bank detail]
  user[Researchers] --> func[Function App: chat page]
  func --> agent[Foundry agent]
  func --> tbl[Table Storage: usage + chat history]
  agent -->|SELECT only| sql
```
</details>

| Component | What it does | Why this service |
|---|---|---|
| **Data Factory** (`adf-ews-*`) | Runs `ews_rebuild`: six steps in order, polls each, stops on any failure, emails | Built-in ordering, retries, timeouts, failure branches and run history. The pipelines are code-generated JSON (`pipeline/adf.py`) deployed by Bicep |
| **Container Apps job** (`job-ews-*`) | Runs one Python step per execution (`pipeline/run_step.py <step>`), 2 vCPU / 4 GiB, scales to zero | The Python needs a pinned environment and up to 20 minutes, which the Functions time limits and ADF's own activities don't fit |
| **Container Registry** (Basic) | Holds the pipeline image, tagged with the git commit | Reproducible runs: a run names the exact code it used |
| **Blob Storage** (container `pipeline`) | Caches raw downloads and processed outputs between steps | Steps run in separate containers; past quarters are downloaded once |
| **Key Vault** | Holds the pseudonym key | The key that maps survivors to pseudonyms never sits in code, images or SQL |
| **Azure SQL** (free offer, schema `ews`) | 495k bank-quarters, red flags, indicator catalog, metrics, calibration, 1,191 guidance passages (full-text) | One serving store for Power BI and the agent. Full-text search covers the guidance with no vector database |
| **Power BI** (push dataset + PBIR report) | One-page dashboard plus a Bank detail drill-down page | The audience already uses it. The report is generated as code (`src/powerbi.py`) |
| **Function App** (Flex Consumption) | Chat page and `/api/ask`, with Entra sign-in and a daily cap per user | Scales to zero. Easy Auth puts sign-in in front of every route with no code |
| **Foundry agent** (gpt-4.1-mini) | Answers questions using fixed, read-only tools | Managed threads and tool calling. The tools run in our process, so the model can't reach anything else |
| **Table Storage** | Per-user daily counter and server-side chat history | Cheap key-value state. History lives server-side so users can't forge it |
| **Monitor alert + budget** | Emails on a failed pipeline run, and at 50/80/100% of a $15 monthly budget filtered on the project tag | FinOps: every resource carries `project`, `environment`, `owner`, `cost-center`, `managed-by` and `component` tags |

**Identity, no keys.** Every service-to-service call uses Entra ID through managed identities:

| Identity | Can do |
|---|---|
| Data Factory | Start and read only its own job |
| Job's identity | Pull the image, read and write the blob container, read one Key Vault secret, write the `ews` schema, publish to the Power BI workspace |
| Function App | Run the agent, read and write its own storage, and only `SELECT` on `ews` |

People sign in with Entra ID, and the deploy scripts run as the operator's `az login`.

## Rebuild pipeline

![Rebuild pipeline with quality gates](img/pipeline.png)

Every arrow means "on success". A failed step or gate stops the run before anything downstream (SQL, Power BI) is
touched, the job retries a failed step once, and Data Factory's Fail activity emails with a pointer to
`ews.pipeline_log`. Gate thresholds live in `config/pipeline.yaml`:

| Step | Gates |
|---|---|
| validate_raw | Every failure label matches the FDIC's published failed bank list (certificate and date); 4,000–12,000 banks per quarter; all Call Report fields present |
| validate_model | Crisis AUC ≥ 0.85; 2022 AUC ≥ 0.75; loss model beats the median baseline; no scored report after 2022-12-31; no survivor named; no pseudonym collisions |
| load | Row counts in SQL equal the build's |
| publish | Power BI answers a query: more than 4,000 banks in 2022 Q4 |
| fetch (guidance) | Every source yields at least 2 passages, and none is a bot-check or blocked page |

## Chat answer path

![How a chat answer is produced and checked](img/chat.png)

1. The page sends the question and an opaque conversation id. The Function App loads earlier turns from Table
   Storage, under the user's hashed id, and checks the daily cap.
2. The Foundry agent picks tools. `get_data` runs one of 12 fixed queries and functions, such as `remediation_plan` /
   `bank_profile` / `scenario`. Arguments are clamped and bound as SQL parameters. `search_guidance` runs a
   full-text search.
3. Tool results carry links built server-side from stored keys: the Power BI bank-detail page, filtered by URL,
   and BankFind for failed banks.
4. After the run, every quote, figure and URL in the answer is matched against the tool results. The page turns
   only verified links on allowed hosts into links and flags anything else. It also offers the exact rows behind
   the answer as CSV or JSON.

Details: [SECURITY.md](SECURITY.md) (threats and defenses), [DASHBOARD.md](DASHBOARD.md) (page and measures).
