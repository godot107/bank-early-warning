# Plan

**Research question:** using only what was public at the time, could a bank's quarterly reports have flagged
its failure within the next year? Did the signals that worked in 2008–2012 still work for the 2023 failures?

## Fixed up front (no tuning on test years)

- Unit: bank-quarter (FDIC CERT x Call Report date), 2001Q1–2023Q4.
- Label: the bank fails in the 365 days after the report becomes public (report date + 45 days). Rows
  where the failure came before publication are dropped. Assistance transactions are not failures.
- Models: rules (Texas ratio, low equity, rate-run), a logistic regression on credit features, a logistic
  regression on all features, and gradient boosting on all features. Hyperparameters are in `src/train.py`
  and are not tuned. There's no validation set because there's nothing to tune. If tuning is added later,
  it uses a validation year before each test year.
- Evaluation: walk-forward by year 2005–2022, with an expanding training window. The training rows'
  outcome windows must close before the first test report is public.
- Metrics: ROC AUC, PR AUC, recall and precision in the riskiest 1% of banks per quarter, and lead time.
- Prediction written down before seeing results: `logit_credit` does well in 2008–2012 (AUC ≥ 0.9, in
  line with prior work) and ranks SVB, Signature and First Republic poorly in 2022Q3/Q4. `rule_rate_run`
  ranks them high. Heartland Tri-State (a 2023 failure attributed to fraud in public reporting) should be
  missed by every model, which shows the limits of the method.

## Phases

| # | Phase | Output | Status |
|---|---|---|---|
| 0 | Scope, prior art, data map | docs/SCOPE.md, PRIOR_ART.md, DATA_SOURCES.md | done |
| 1 | Ingest FDIC financials + failures + FRED | `src/fetch.py`, data/raw | done |
| 2 | Panel: features + as-of labels + tests | `src/panel.py`, tests | done |
| 3 | EDA notebook: failure waves, ratio paths before failure (event-time plots), 2022 securities losses | notebooks/eda.ipynb | first pass |
| 4 | Walk-forward backtest + 2023 case study + leaky contrast | `src/train.py`, reports/RESULTS.md | first pass |
| 5 | Interpretation: coefficients, permutation importance, per-bank event-time charts for named failures | reports/figures | |
| 6 | Robustness: horizon 2y, lag 60d, size buckets, excluding the 3 large 2023 banks, bootstrap CIs by bank | | |
| 7 | Optional text: 10-K risk-factor language for listed holding companies (EDGAR) vs the numbers | | optional |
| 8 | Dashboard (Power BI, 1 page: score, top 5 + reasons, red flags + remediation, what-if) + Foundry analyst chat | docs/DASHBOARD.md | done 2026-11-24 |
| 9 | README + blog post + executed notebook | blog/, notebooks/ | |

## Known risks

- **Few positives after 2012** (about 60 failures in 2013–2023). Quiet-period metrics will have wide
  intervals, so bootstrap by bank.
- **Survivorship and mergers.** A weak bank acquired before failing is labeled 0. This is a known source
  of noise. Note it, and don't "fix" it with hindsight.
- **Restated and estimated fields.** DEPUNINS is an estimate filed by the bank. Securities fair values are
  as reported.
- **Three of the five 2023 failures were very large banks.** Check results with and without size controls.

## First-pass outcome vs the written predictions (2026-11-24)

- 2008–2012 AUC ≥ 0.9: **held** (logit_credit 0.92, hgb 0.96). The Texas-ratio rule matched or beat the
  trained models on watch-list recall, because 2001–2007 offered few failures to learn from.
- SVB/Signature/FRB ranked poorly by the credit model: **held** (2022Q4 credit-model ranks #3,746, #2,996
  and #3,689 of 4,773).
- rule_rate_run ranks them high: **held** (#75, #268, #628), and it is weak on 2008 (AUC 0.60). This needs
  the hindsight caveat (README).
- Heartland Tri-State missed by every model: **mostly held** (#300–990, never in the top 1%).
- Not predicted: Citizens Bank (Sac City), a loan-loss failure, was caught by the credit models (#25).
