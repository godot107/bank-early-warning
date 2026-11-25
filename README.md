# Could the reports have warned us? Bank failures, 2001–2023

Every insured U.S. bank files a public financial report each quarter. This project asks a simple
historical question: **using only what was public at the time, could those reports have flagged a bank's
failure in the following year?** It also asks whether the signals that worked for the 2008–2012 wave
still worked when Silicon Valley Bank, Signature Bank and First Republic failed in 2023.

> Scope: historical research only. Data ends in 2023. Only banks that actually failed are named, and
> nothing here rates banks that are open today ([docs/SCOPE.md](docs/SCOPE.md)). Public data from the FDIC
> and FRED; not affiliated with or endorsed by any agency.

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

**Leakage check.** A random split of bank-quarters scores ROC AUC 0.993, compared with 0.88 for the same
model frozen at the end of 2007 and tested on the crisis. The random split lets later quarters of the same
bank, and future failures, leak into training.

## The dashboard and the analyst chat

One Power BI page answers *"Which banks looked most at risk, why, and what would help?"* for any quarter
from 2005 to 2022 ([docs/DASHBOARD.md](docs/DASHBOARD.md)):

- **Risk score (0–100) and tier.** The score is the worse of the credit model and the rates-and-run lens.
  Tiers: Critical = riskiest 1%, High = top 5%, Elevated = top 20%. In 2008 Q4, 22% of the 176 Critical banks
  failed within a year, against a base rate of about 0.35%.
- **Top 5 banks that quarter, with reasons.** Each row shows the model's two main drivers, the worst red flag,
  and the dollars of defaulted loans that would push the bank to the 2% capital line.
- **Red flags and remediation.** There are 14 indicators, each tied to its basis (law, interagency guidance,
  research or rule of thumb), with the typical supervisory step and what the bank itself can do
  ([docs/INDICATORS.md](docs/INDICATORS.md)).
- **What-if scenarios.** You can set a rate rise, securities duration, a run by uninsured depositors, loan
  defaults and loss given default. The page then counts the banks that fall to 2% capital or can't cover the
  run, and lists the weakest. Example: at 2022 Q4, with +300 bp, a 6-year duration and 25% of uninsured
  deposits leaving, 1,334 of 4,773 banks fall to 2% or below on a market-value basis.

A **chat analyst** (an Azure AI Foundry agent behind Entra sign-in) answers questions about the same data and
the guidance behind it: the PCA statute and FDIC enforcement manual, the 2006 CRE guidance, interest-rate-risk
guidance, the SVB and Signature reviews, and the Resolutions Handbook. It cites a source for each claim, and every
quote and figure is checked against what its tools returned. It passes 10 of 10 on a fixed evaluation
(`tools/ask_eval.py`, about $0.03 per run), including refusing to unmask anonymized banks and declining to name
a bank as "likely to fail next year".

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

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python src/fetch.py      # ~10 min, free public API, cached
.venv/bin/python src/panel.py
.venv/bin/python src/train.py      # writes reports/RESULTS.md
.venv/bin/pytest -q tests
.venv/bin/python tools/build_notebook.py

# dashboard + chat (Azure; see CLAUDE.md for the one-time order)
.venv/bin/python src/score.py && .venv/bin/python src/guidance.py && .venv/bin/python src/load_sql.py
(cd src && ../.venv/bin/python powerbi.py publish && ../.venv/bin/python powerbi.py report)
.venv/bin/python src/agent.py create && app/deploy.sh && .venv/bin/python tools/ask_eval.py
```

## Limits

- After 2012 failures are rare (about 60 in 2013–2023), so quiet-period metrics are noisy. Bootstrap
  intervals are on the to-do list.
- A weak bank that was acquired before it failed counts as "did not fail."
- Uninsured deposits are the banks' own estimates, and Call Reports are sometimes amended.
- Three of the five 2023 failures were among the largest banks in the country, so size matters a lot.
  Robustness checks by size are on the to-do list.
