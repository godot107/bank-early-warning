# Could the reports have warned us? Bank failures, 2001–2023

Every insured U.S. bank files a public financial report each quarter. This project asks a simple
historical question: **using only what was public at the time, could those reports have flagged a bank's
failure in the following year?** It also asks whether the signals that worked for the 2008–2012 wave
still worked when Silicon Valley Bank, Signature Bank and First Republic failed in 2023.

> Scope: historical research only. Data ends in 2023. Only banks that actually failed are named, and
> nothing here rates banks that are open today ([docs/SCOPE.md](docs/SCOPE.md)). Public data from the FDIC
> and FRED; not affiliated with or endorsed by any agency. **Informational research only, not financial,
> investment or legal advice.**

## The short answer (first pass, `reports/RESULTS.md`)

> **Why not accuracy?** Bank failures are rare: about 1 in 300 bank-quarters even in 2008–2012, and 1 in 1,500
> in 2024–2025. A model that never predicts a failure is **99.9% accurate and useless**. So every result here
> asks something harder:
> - **ROC AUC:** pick a bank that failed and one that didn't; how often does the failed one score riskier?
>   Guessing gives 0.5.
> - **Recall in the riskiest 1%:** what share of the failures did the top tier catch?
> - **Lift:** how much more often a flagged bank failed than an average one.
>
> The models weight each failure as heavily as all the survivors combined (`class_weight="balanced"`). Tiers are
> percentiles within each quarter, so there's always a top 1% to check. Probabilities are calibrated back to real
> failure rates and compared with simply predicting the base rate. Training-free rules such as the Texas ratio are
> judged the same way.

**For the 2008–2012 wave: yes, and simple rules did as well as models.** Banks that failed had rising bad
loans, shrinking capital and losses for quarters beforehand. The models below are tested year by year and
retrained only on outcomes already known at each prediction date.

| 2008–2012, out of time | ROC AUC | share of next-year failures in the riskiest 1% of banks |
|---|---|---|
| Logistic regression (credit ratios) | 0.92 | 34% |
| Gradient boosting (all ratios) | 0.96 | 35% |
| "Texas ratio" rule (bad loans ÷ capital + reserves), no training | 0.96 | 43% |

411 of the 465 banks that failed in 2008–2012 were in the riskiest 5% at their last report. Half had been
flagged continuously for at least 12.7 months.

**For 2023: the 2008-style models looked in the wrong place.** On its last report before failing
(2022Q4), the credit-trained logistic model ranked SVB **#3,746 of 4,773** banks, which put it among the
*safer* ones. SVB had few bad loans and a reported Tier 1 leverage ratio of 8%. The risk was elsewhere:
about $15B of unrealized losses on held-to-maturity bonds (close to its $15.5B of equity), plus 94% of
deposits uninsured and able to leave quickly.

| 2022Q4 report, rank of 4,773 (1 = riskiest) | credit model | "rate + run" rule |
|---|---|---|
| Silicon Valley Bank | #3,746 | **#70** |
| Signature Bank | #2,996 | #269 |
| First Republic Bank | #3,689 | #630 |
| Citizens Bank (Sac City, IA; failed on loan losses) | **#25** | #239 |
| Heartland Tri-State Bank (failed amid reported fraud) | #990 | #503 |

The rate-and-run rule multiplies unrealized securities losses (relative to equity) by the uninsured share
of deposits. It needs no training, and it does poorly on 2008 (AUC 0.60), where the cause was bad loans.
**An important caveat:** this rule writes down a mechanism that became well understood *after* March
2023. The fair conclusion is that the ingredients were in the public reports and were not hidden; it is
not that a 2022 analyst would have built this exact score. A model can only learn failure patterns it has
already seen, and 2001–2021 had no failures of this kind.

**Forward test, 2024–2026: the ranking held, the probabilities didn't** ([reports/FORWARD.md](reports/FORWARD.md),
pre-registered in [docs/FORWARD_TEST.md](docs/FORWARD_TEST.md)). The model was frozen at the end of 2023 and scored
on reports first public in 2024 or later. Ten banks failed in that window, through 2026-11-24.
- **7 of 10 failed banks reached the Critical tier** (the riskiest 1%) before failing. Republic First (2024)
  was #25 of about 4,660 through the rates-and-run lens.
- Banks in the Critical tier were followed by a failure **about 30× as often** as the average bank: 13 of 606
  bank-quarters vs a base rate of 0.07%.
- **Missed:** three small banks (First National Bank of Lindsay, Pulaski Savings, Santa Anna National) never
  reached High.
- **Two predictions failed.**
  - The combined score's ROC AUC was **0.79**, below the 0.85 written down beforehand (95% interval 0.63–0.99,
    only 10 failures). The credit lens alone scored 0.84. The rates-and-run lens fell to 0.44 because many banks
    still carried bond losses and didn't fail.
  - The calibrated probability **under-predicted** (11.7 expected vs 25 observed), not over-predicted. It had been
    fitted on 2021–2023, a period with only 19 failures and 2022's distorted scores. Its curve is so flat that the
    riskiest banks still read about 0.1%.

  Lesson: ranking survives a regime change much better than a probability does.

**A late failure, and what the regulators' public orders add** ([reports/FORWARD_POST.md](reports/FORWARD_POST.md),
[reports/ENFORCEMENT.md](reports/ENFORCEMENT.md)). United Fidelity Bank, fsb ($5.9B, Evansville, Indiana) closed on
2026-11-27, three days after the forward test's cutoff. The frozen model kept it at Elevated or below for almost
three years. It ranked #1 of 4,284 only on its last report: 89% of its loans were apartment loans, and nonaccrual
loans jumped from 0.5% to 71% in one quarter. The one public warning that came much earlier was an OCC consent order
(October 2023).

Why the model missed it (peer percentiles and the model's own log-odds breakdown in FORWARD_POST.md):
- **Bad loans and capital looked ordinary.** Its bad-loan and Texas ratios sat between the 27th and 67th
  percentile of all banks, and its equity ratio near the 40th. Those inputs added almost nothing to its score.
- **The model did see what was unusual.** At the 2025 Q3 report, expensive funding (top 1% cost of funds), bond
  losses, brokered deposits (top 4%), real estate relative to capital (top 7%) and weak earnings together added
  about +5.3 to its log-odds against the median bank.
- **Two counterweights cancelled most of it.** A 91% real-estate share of loans subtracted 1.9, and capital after
  bond losses subtracted 1.2 (with net interest margin, 3.6 in all). The model holds several overlapping measures
  of the same things, and in the 2001–2023 data a high real-estate share, *given* the real-estate-to-capital ratio,
  went with fewer failures. So the net push left it around the 80th percentile, in the Elevated tier, and its 1-year
  failure probability (0.03–0.04%) was about the same as the average bank's.
- **The losses appeared in one report.** Nonaccrual loans went from 0.5% to 71% in a single quarter, which leaves
  nothing in the earlier reports to rank.
- **History had no similar case.** Only one earlier failed bank had more than half its loans in multifamily, and
  such banks failed *less* often than average, so a refit on hindsight doesn't help either.
- **It wasn't a run.** Uninsured deposits were below the median (23rd–53rd percentile), so the rates-and-run lens
  didn't flag it.

So we added OCC and OTS enforcement history (FDIC and Federal Reserve orders could not be downloaded):
- Banks under an open order failed within a year at **8.9×** the rate of others. With a PCA or capital directive,
  79% of banks failed.
- As a **model feature** it added nothing (it mostly overlaps with weak financials). As a **separate flag** beside
  the tier, "High+ OR under order" caught **84%** of failing bank-quarters instead of 77%, at 1.4× the flags.
- In the 2008–2012 crisis the financial data usually moved first; in 2013–2023 the order came first for 14 of the 15 failed banks that had both.
- United Fidelity met every numeric target in its order (capital up, brokered deposits halved) while earnings stayed
  negative. A tracker built on public data would have read it as recovering.

**Do the remediation steps happen, and which paths worked?** ([reports/REMEDIATION.md](reports/REMEDIATION.md)).
The chat analyst's plans come from a fixed, sourced catalog (`src/kpis.py`), not from the model. To check them
against history, we took each bank's first quarter in the Critical tier (1,814 banks, 2005–2021) and looked at its
report a year later:
- **The steps are real.** Raising capital, cutting construction and real estate loans, replacing brokered deposits
  and shrinking all happened at scale (28–39% of eligible banks each).
- **Raising capital and returning to profit separated the survivors from the failures.** Each was managed by
  25–48% of the banks that merged or stayed open, against 5–11% of the banks that failed.
- **Shrinking is not a path out.** 65% of the banks that failed shrank, mostly by force (loans running off,
  brokered funding cut off).
- **A playbook by situation** (capital below a PCA line, bad loans above capital, concentrations, brokered funding,
  rate losses, losing money) lists each option, how often banks managed it, and how they ended. For example: of
  banks with bad loans above capital + reserves, the 35% that cut commercial real estate loans failed 46% of the
  time, against 75% for those that didn't.
- **Supervisors usually moved first:** 62% of OCC/OTS banks that later failed were already under a public order
  when they entered Critical, against 14% of those that didn't fail.
- **Descriptive, not causal.** Banks able to raise capital were often healthier to begin with, and whether investors
  would put in money isn't in any public report.

**Leakage check.** A random split of bank-quarters scores ROC AUC 0.993, compared with 0.88 for the same
model frozen at the end of 2007 and tested on the crisis. The random split lets later quarters of the same
bank, and future failures, leak into training.

## The dashboard and the analyst chat

A Power BI report answers *"Which banks looked most at risk, why, and what would help?"* for any quarter from 2005
to 2022 ([docs/DASHBOARD.md](docs/DASHBOARD.md)):

![Dashboard, 2008 Q4: 176 banks in the Critical tier, 22% of which failed within a year](docs/img/dashboard.png)


- **Risk score (0–100) and tier.** The score is the worse of the credit model and the rates-and-run lens.
  Tiers: Critical = riskiest 1%, High = top 5%, Elevated = top 20%. In 2008 Q4, 22% of the 176 Critical banks
  failed within a year, against a base rate of about 0.35%.
- **Top 5 banks that quarter, with reasons.** Each row shows the model's two main drivers, the worst red flag,
  and the dollars of defaulted loans that would push the bank to the 2% capital line.
- **Red flags and remediation.** There are 21 indicators, each tied to its basis (law, interagency guidance,
  research or rule of thumb), with the typical supervisory step and what the bank itself can do
  ([docs/INDICATORS.md](docs/INDICATORS.md)). They include the whole Prompt Corrective Action (PCA) ladder:
  leverage, Tier 1 and total risk-based capital, and CET1. Each is judged by the rule in force on the report date,
  because the thresholds moved in 2015.
- **Bank detail page.** For one bank: its risk score over time, every red flag with the bank's value against the
  threshold, and its loan book by type (balance, noncurrent, charge-offs, noncurrent against Tier 1 capital). The
  Top 5 tables and every chat answer link to it, already filtered to that bank and quarter.
- **What-if scenarios.** You can set a rate rise, securities duration, a run by uninsured depositors, loan
  defaults and loss given default. The page then counts the banks that fall to 2% capital or can't cover the
  run, and lists the weakest. Example: at 2022 Q4, with +300 bp, a 6-year duration and 25% of uninsured
  deposits leaving, 1,334 of 4,773 banks fall to 2% or below on a market-value basis.

![Bank detail page, opened from a chat link: Corus Bank, 2008 Q4](docs/img/bank_detail.png)

A **chat analyst** (an Azure AI Foundry agent behind Entra sign-in) answers questions about the same data and
the guidance behind it, from 20 primary sources:
- the PCA statute, rules and FDIC manuals;
- the grounds for closing a bank (12 U.S.C. 1821);
- brokered-deposit and rate-cap rules;
- the 2006 CRE guidance and interest-rate-risk guidance;
- the SVB and Signature reviews, the Resolutions Handbook, and research.

What it does:
- **Links you can check.** Every bank it names links to that bank's Power BI detail page. Failed banks also get
  their FDIC record.
- **Remediation plans.** "Draft a remediation plan for Corus Bank in 2008 Q4" returns the breached flags, the loan
  books driving them and the capital gap. It then lays out steps for now, 90 days and 12 months, each tagged
  supervisor or bank, with sources.
- **Hand-off.** Each answer can be downloaded with its evidence, the exact rows the tools returned, as CSV or JSON.
- **Checks.** Every quote, figure and link is matched against those rows, and an unverified link is never
  clickable.

<details><summary>Example: a remediation plan, with links and evidence downloads (screenshot)</summary>

![Chat answer: remediation plan for Corus Bank, 2008 Q4](docs/img/chat_remediation_plan.png)
</details>

A fixed evaluation (`tools/ask_eval.py`, 17 questions) covers accuracy, refusing to unmask anonymized banks,
declining to name a bank as "likely to fail", declining investment advice, and ignoring an injected link.

**Security: built to assume the model will be fooled** ([docs/SECURITY.md](docs/SECURITY.md)). The analyst's
database identity can only read, so "delete the tables" fails in SQL whatever the model says. The model picks from
fixed queries with clamped, parameterized arguments and never writes SQL. The pseudonym key isn't anywhere the
chat can reach. Chat history is kept server-side, so a user can't forge what the analyst "said" earlier.

**On "the FDIC stepping in":** before a bank fails, the tools are supervisory: exams, MOUs, consent orders,
Prompt Corrective Action, and marketing the bank to acquirers. Since 1991 the FDIC must choose the least
costly resolution, and the systemic-risk exception (used in March 2023) applies only once a bank is in
receivership.

## How much would it cost, and can we trust the probabilities?

- **Failure probability (1 year).** The model's own earlier out-of-sample record calibrates it (Platt scaling on
  outcomes resolved in the last 3 years, a window chosen on 2005–2012 only). On 2013–2022 it expected 349
  bank-quarter failures against 215 observed. It lags regime shifts: the 2008 onset was badly under-predicted.
- **Expected cost to the FDIC's insurance fund** = probability × assets × predicted loss rate if the bank failed.
  The loss rate is learned from the FDIC's published cost of every failure since 2001. Banks larger than any
  failure the model had seen get no estimate. Checked against what the FDIC actually lost (average quarter):
  2010 $5.9B expected vs $7.1B actual, 2011 $2.8B vs $3.1B. It misses the 2007–09 onset and 2022.

## Rebuilt by Azure Data Factory, with quality gates

`ews_rebuild` runs fetch → validate raw → build → validate model → load SQL → publish. Each step is a Container
Apps job execution, and any failed gate stops the run before SQL or Power BI is touched, then emails. The gates
include reconciling every failure label with the FDIC's own failed bank list (566 of 566 match by certificate
and date), AUC floors, the scope rule, and pseudonym checks. Infrastructure is Bicep, settings and tags come
from `config/*.yaml`, and a monthly budget covers everything tagged `project=bank-early-warning`.

## How it works

```
FDIC BankFind API ──► src/fetch.py ──► data/raw (92 quarters, ~665k bank-quarters, 566 failures)
                                         │
                       src/panel.py: 28 ratios (capital, bad loans, earnings, CRE concentration,
                       funding, unrealized securities losses, uninsured deposits) + as-of label
                                         │
                       src/split.py: train only on outcomes known before each prediction date
                                         │
                       src/train.py: walk-forward 2005–2022, 2023 case study, leaky contrast
```

- **As-of label:** a report is treated as public 45 days after quarter end. The label is "failed within
  the next 365 days." Failures that happened before the report was public are dropped, because they
  were too late to warn about.
- **Models:** 3 rules, 2 logistic regressions and gradient boosting. Settings were fixed in advance with
  no tuning, and the expected results were written down before the first run ([docs/PLAN.md](docs/PLAN.md)).
- Prior work and how this differs: [docs/PRIOR_ART.md](docs/PRIOR_ART.md). Data and assumptions:
  [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).
- Exploration with charts: [notebooks/eda.ipynb](notebooks/eda.ipynb) (executed).

## Run it

Locally the research is free and needs only Python. The Azure deployment adds the dashboard, the chat analyst and
the gated rebuild. Both paths are in [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python src/fetch.py && .venv/bin/python src/panel.py && .venv/bin/python src/train.py   # -> reports/RESULTS.md
.venv/bin/pytest -q tests
```

## Architecture

![Architecture](docs/img/architecture.png)

Data Factory runs a six-step rebuild in a Container Apps job. Every step has quality gates, and any failure stops the
run before Azure SQL or Power BI change. Power BI and a Foundry chat agent read the same SQL tables. The agent uses
fixed read-only tools, and every quote, figure and link in its answers is checked against the data. More in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): the pipeline and chat diagrams, and the role of each service.

## Documentation

| Read this | For |
|---|---|
| [GETTING_STARTED.md](docs/GETTING_STARTED.md) | Running locally; deploying to Azure; costs; teardown |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Diagrams, services and identities, quality gates, the path of a chat answer |
| [DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md) | Why each choice was made, and what it cost |
| [LESSONS.md](docs/LESSONS.md) | Findings about failures, data surprises, engineering and AI lessons |
| [DASHBOARD.md](docs/DASHBOARD.md) | The Power BI pages, measures and definitions |
| [INDICATORS.md](docs/INDICATORS.md) | The 21 red flags: thresholds, legal basis, supervisory steps and bank actions |
| [FORWARD_TEST.md](docs/FORWARD_TEST.md) → [FORWARD.md](reports/FORWARD.md) | The pre-registered 2024–2026 test and its results |
| [FORWARD_POST.md](reports/FORWARD_POST.md) | Closings after the forward test's cutoff (United Fidelity Bank, 2026) |
| [ENFORCEMENT_SCOPE.md](docs/ENFORCEMENT_SCOPE.md) → [ENFORCEMENT.md](reports/ENFORCEMENT.md) | Public enforcement orders as a warning signal, and how orders end |
| [REMEDIATION.md](reports/REMEDIATION.md) | What Critical-tier banks did next, and a playbook of paths by situation |
| [SECURITY.md](docs/SECURITY.md) | Prompt injection, least privilege and answer checks |
| [INVESTORS.md](docs/INVESTORS.md) | How failed-bank assets are sold; loss and loan-book history |
| [SCOPE.md](docs/SCOPE.md) · [DATA_SOURCES.md](docs/DATA_SOURCES.md) · [GROUNDING.md](docs/GROUNDING.md) · [PRIOR_ART.md](docs/PRIOR_ART.md) | Rules, data, fact checks against the FDIC, related research |

## For investors and acquirers

When a bank fails, the FDIC sells its loans and other assets by sealed-bid auction, generally below book value.
[docs/INVESTORS.md](docs/INVESTORS.md) explains how that works, citing the FDIC Resolutions Handbook. It also shows
what this public data says about failed banks:
- what their failures cost the fund, by period: median loss of 23% of assets in 2008–2012;
- what their loan books looked like at their last report: construction loans typically about 30% noncurrent.

The project's tools cover failed banks only, never open ones. Informational only, not investment advice.

## Limits

- After 2012 failures are rare (about 60 in 2013–2023), so quiet-period metrics are noisy. Bootstrap
  intervals are on the to-do list.
- A weak bank that was acquired before it failed counts as "did not fail."
- Uninsured deposits are the banks' own estimates, and Call Reports are sometimes amended.
- Three of the five 2023 failures were among the largest banks in the country, so size matters a lot.
  Robustness checks by size are on the to-do list.
