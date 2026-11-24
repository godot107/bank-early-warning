# Could the reports have warned us? Bank failures, 2001–2023

Every insured U.S. bank files a public financial report each quarter. This project asks a simple
historical question: **using only what was public at the time, could those reports have flagged a bank's
failure in the following year?** It also asks whether the signals that worked for the 2008–2012 wave
still worked when Silicon Valley Bank, Signature Bank and First Republic failed in 2023.

> Scope: historical research only. Data ends in 2023. Only banks that actually failed are named, and
> nothing here rates banks that are open today ([docs/SCOPE.md](docs/SCOPE.md)). Public data from the FDIC
> and FRED; not affiliated with or endorsed by any agency.

## The short answer (first pass, `reports/RESULTS.md`)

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
about $15B of unrealized losses on held-to-maturity bonds (close to its $15.5B of equity), plus 86% of
deposits uninsured and able to leave quickly.

| 2022Q4 report, rank of 4,773 (1 = riskiest) | credit model | "rate + run" rule |
|---|---|---|
| Silicon Valley Bank | #3,746 | **#75** |
| Signature Bank | #2,996 | #268 |
| First Republic Bank | #3,689 | #628 |
| Citizens Bank (Sac City, IA; failed on loan losses) | **#25** | #238 |
| Heartland Tri-State Bank (failed amid reported fraud) | #990 | #500 |

The rate-and-run rule multiplies unrealized securities losses (relative to equity) by the uninsured share
of deposits. It needs no training, and it does poorly on 2008 (AUC 0.60), where the cause was bad loans.
**An important caveat:** this rule writes down a mechanism that became well understood *after* March
2023. The fair conclusion is that the ingredients were in the public reports and were not hidden; it is
not that a 2022 analyst would have built this exact score. A model can only learn failure patterns it has
already seen, and 2001–2021 had no failures of this kind.

**Leakage check.** A random split of bank-quarters scores ROC AUC 0.993, compared with 0.88 for the same
model frozen at the end of 2007 and tested on the crisis. The random split lets later quarters of the same
bank, and future failures, leak into training.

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
```

## Limits

- After 2012 failures are rare (about 60 in 2013–2023), so quiet-period metrics are noisy. Bootstrap
  intervals are on the to-do list.
- A weak bank that was acquired before it failed counts as "did not fail."
- Uninsured deposits are the banks' own estimates, and Call Reports are sometimes amended.
- Three of the five 2023 failures were among the largest banks in the country, so size matters a lot.
  Robustness checks by size are on the to-do list.
