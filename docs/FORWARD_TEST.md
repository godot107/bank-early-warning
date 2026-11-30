# Forward test: 2024–2025 failures, model frozen at the end of 2023

Written and committed **before** any Call Report after 2023 Q4 or any failure after 2023 was downloaded. The
2023 Q4 report was already in the study data, but it had never been labeled, scored or used for training.
Results go in `reports/FORWARD.md`, and this file is not edited after the run except to add a link to them.

**Results:** [reports/FORWARD.md](../reports/FORWARD.md) (run 2026-11-24).
**Addendum** (closings after the outcome cutoff; a case study that changes none of the results):
[reports/FORWARD_POST.md](../reports/FORWARD_POST.md) (`src/forward_post.py`, added 2026-11-30).

## Why

Every result in the study so far is a backtest. It's walk-forward and leakage-controlled, but the methods were
chosen while looking at 2001–2023. Failures since then are a true forward test: none of that data existed when
the model's design, features, settings and calibration choice were fixed.

## Frozen setup (nothing below changes after seeing results)

- **Test reports:** every quarterly report first public in 2024 or later whose one-year outcome window has
  closed by 2026-11-24 (the outcome as-of date). That's report dates 2023 Q4 through 2025 Q3 (8 quarters).
  Same label rule as the study: public 45 days after the quarter, failure within the next 365 days.
- **Model:** the same walk-forward logistic regression (`train.logit(ALL_FEATURES)`, same features, C = 0.1,
  balanced). It's trained **once**, on study rows whose outcome window closed by 2023-12-31, so the 2024+ test
  rows never influence it.
- **Probability:** the dashboard's chosen calibration (`pd_recent`). That's Platt scaling on the model's own
  out-of-sample record with outcomes resolved 2021–2023, with scores clamped to the calibration range.
- **Risk score, tiers, rates-and-run lens:** exactly as in `src/score.py`. They're shared code, not copied.
- **Metrics:**
  - pooled ROC AUC of the risk score and of each lens;
  - recall in the Critical (top 1%) and High (top 5%) tiers;
  - per failed bank, its best rank and tier and how early it first reached High;
  - expected vs observed failures by report year.

## Predictions (written before the run)

1. The combined risk score's pooled ROC AUC is **≥ 0.85**. Quiet years 2013–2021 gave 0.97, and 2022 gave 0.91.
   With only a handful of failures, the interval will be wide.
2. **At least half** of the failed banks reach the High tier (top 5%) in at least one report before failing.
3. **Republic First Bank (2024)** reaches High or Critical through the **rates-and-run lens** rather than the
   credit lens, a smaller version of the 2023 pattern.
4. Calibration **over-predicts**: expected failures are at least 2× those observed. In 2022, rate-driven
   negative equity read as credit insolvency (expected 50, observed 12), and those securities losses were still
   on the books in 2024.
5. At least one failure is **missed** (never above Elevated). Small-bank failures driven by fraud or sudden
   losses don't show in quarterly ratios.

## What gets published (scope rule, unchanged in spirit)

- **Failed banks are named**, with their rank, tier and lead time.
- **Banks that didn't fail** appear only in totals (tier counts, AUC, calibration). There are no per-bank rows,
  even under pseudonyms, and no 2024+ data in SQL, Power BI or the chat. Recent quarters of banks still in
  business are too easy to re-identify.
- Nothing after 2025 Q3 is scored, and there are no statements about any bank today.
