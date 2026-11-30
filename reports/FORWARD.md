# Forward test results

Pre-registered in [docs/FORWARD_TEST.md](../docs/FORWARD_TEST.md). The model was frozen at the end of 2023 and scored on 8 report quarters (2023-12-31..2025-09-30, 36,538 bank-quarters). Outcomes are as of 2026-11-24. 25 bank-quarters were followed by a failure within a year.

## Headline

- **ROC AUC (risk score): 0.788**, with a 95% bank-bootstrap interval of 0.628–0.991. The credit lens alone scores 0.844 and the rates-and-run lens 0.439.
- **Critical tier** (top 1%): 606 bank-quarters, 13 followed by a failure within a year (recall 0.52).
- **High tier** (top 5%): 2,937 bank-quarters, 14 followed by a failure within a year (recall 0.56).
- **Elevated tier** (top 20%): 11,297 bank-quarters, 17 followed by a failure within a year (recall 0.68).
- **Calibration:** expected 11.7 failing bank-quarters vs 25 observed. Brier score 0.000684 vs 0.000692 for the base rate.

## Pre-registered predictions vs results

| # | Prediction (docs/FORWARD_TEST.md) | Result | Held? |
|---|---|---|---|
| 1 | Risk score ROC AUC ≥ 0.85 | 0.788 (95% CI 0.628–0.991) | **no** |
| 2 | At least half of failed banks reach High (top 5%) | 7 of 10 | yes |
| 3 | Republic First reaches High+ via the rates-and-run lens | Critical, Rates & run | yes |
| 4 | Calibration over-predicts (expected ≥ 2× observed) | expected 11.7 vs observed 25 | **no** |
| 5 | At least one failure missed (never above Elevated) | 3: First Nb Of Lindsay, Pulaski Savings Bank, Santa Anna National Bank | yes |

## Each failed bank

Lead days count from the first report public in 2024 or later at High or above. A bank already High in the first forward report (public 2024-02-14) may have been flagged earlier in the study data, so its lead time is a lower bound.

| Bank | Failed | Assets $M | Reports scored | Best (score, tier, rank, lens, report) | Last report before failure | First High+ public | Lead days |
|---|---|---|---|---|---|---|---|
| Republic Bank (PHILADELPHIA, PA) | 2024-04-26 | 5866.2 | 1 | 99.6, Critical, #25 of ~4,658, Rates & run, 2023-12-31 | 99.6 Critical (Rates & run), PD 0.1% | 2024-02-14 | 72 |
| First Nb Of Lindsay (LINDSAY, OK) | 2024-10-18 | 107.8 | 3 | 61.7, Normal, #2491 of ~4,610, Credit, 2024-06-30 | 61.7 Normal (Credit), PD 0.0% | — | — |
| Pulaski Savings Bank (CHICAGO, IL) | 2025-01-17 | 49.5 | 4 | 72.8, Normal, #1935 of ~4,588, Credit, 2024-09-30 | 72.8 Normal (Credit), PD 0.0% | — | — |
| Santa Anna National Bank (SANTA ANNA, TX) | 2025-06-27 | 76.9 | 6 | 89.4, Elevated, #747 of ~4,536, Rates & run, 2024-12-31 | 88.6 Elevated (Rates & run), PD 0.0% | — | — |
| Metropolitan Capital B&T (CHICAGO, IL) | 2026-01-30 | 261.2 | 8 | 99.9, Critical, #7 of ~4,452, Credit, 2025-09-30 | 99.9 Critical (Credit), PD 0.1% | 2024-02-14 | 716 |
| Community Bank And Trust - West Georgia (LAGRANGE, GA) | 2026-05-01 | 305.7 | 8 | 99.7, Critical, #18 of ~4,452, Credit, 2025-06-30 | 99.7 Critical (Credit), PD 0.1% | 2024-02-14 | 807 |
| Kentland Fs&La (KENTLAND, IN) | 2026-07-10 | 3.8 | 8 | 100.0, Critical, #2 of ~4,452, Credit, 2025-09-30 | 100.0 Critical (Credit), PD 0.1% | 2024-02-14 | 877 |
| Small Business Bank (LENEXA, KS) | 2026-07-17 | 72.9 | 8 | 99.1, Critical, #66 of ~4,452, Credit, 2025-09-30 | 99.1 Critical (Credit), PD 0.0% | 2025-05-15 | 428 |
| Nano Banc (IRVINE, CA) | 2026-09-25 | 908.5 | 8 | 99.9, Critical, #8 of ~4,452, Credit, 2025-09-30 | 99.9 Critical (Credit), PD 0.1% | 2025-08-14 | 407 |
| Tioga-Franklin Savings Bank (PHILADELPHIA, PA) | 2026-08-21 | 71.7 | 8 | 99.6, Critical, #25 of ~4,452, Credit, 2024-09-30 | 99.6 Critical (Credit), PD 0.1% | 2024-02-14 | 919 |

## Deviations from the pre-registration

- The FDIC API failures table ends 2026-07-17. 2 later closing(s) were taken from the FDIC's published failed bank list: Nano Banc (2026-09-25), Tioga-Franklin Savings Bank (2026-08-21). Their assets and cost come from the bank's last report, not the FDIC's estimate (not yet published in the API).

## Closings after the outcome cutoff (addendum, not in the results above)

These banks closed after 2026-11-24, so the pre-registered run scored them as survivors. Every number above is unchanged. Details in [FORWARD_POST.md](FORWARD_POST.md).

- **United Fidelity Bank, fsb (Evansville, IN)**, closed 2026-11-27. Best in the pre-registered window: 84.1, Elevated (#1,175 of 4,589, 2024-09-30); none of those reports had the closing within its one-year window, so the AUC and recall above are unaffected. Last report before the closing (2026-09-30, public 2026-11-14, 4 report(s) after the window): 100.0, Critical (#1 of 4,284, Credit).

## By report year (calibration)

| Report year | Expected | Observed |
|---|---|---|
| 2023 | 1.5 | 3 |
| 2024 | 6.0 | 9 |
| 2025 | 4.3 | 13 |

Banks that didn't fail appear only in these totals (docs/FORWARD_TEST.md, publication rule).
