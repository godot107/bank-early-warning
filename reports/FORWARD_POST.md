# Forward test addendum: closings after the outcome cutoff

The pre-registered forward test ([FORWARD.md](FORWARD.md)) counted failures through 2026-11-24. Banks below closed later (FDIC failed bank list as of 2026-11-30). They are scored with the same frozen end-2023 model, on every report public before the closing, through the latest report fetched (2026-09-30). Reports after 2025-09-30 are outside the pre-registered window, and their outcome windows are still open, so they add no AUC, recall or calibration numbers. This is a case study, not a result.

## United Fidelity Bank, fsb (Evansville, IN), closed 2026-11-27

| Report | Public | Assets $M | Score | Tier | Rank | Lens | Credit pct | Rate pct | 1-yr PD | Note |
|---|---|---|---|---|---|---|---|---|---|---|
| 2023-12-31 | 2024-02-14 | 6,353.4 | 83.0 | Elevated | #1,209 of 4,658 | Credit | 83.0 | 62.2 | 0.04% | pre-registered window |
| 2024-03-31 | 2024-05-15 | 6,380.8 | 57.7 | Normal | #2,729 of 4,640 | Credit | 57.7 | 52.5 | 0.03% | pre-registered window |
| 2024-06-30 | 2024-08-14 | 6,380.6 | 69.0 | Normal | #2,082 of 4,610 | Credit | 69.0 | 58.7 | 0.03% | pre-registered window |
| 2024-09-30 | 2024-11-14 | 6,386.0 | 84.1 | Elevated | #1,175 of 4,589 | Credit | 84.1 | 61.6 | 0.04% | pre-registered window |
| 2024-12-31 | 2025-02-14 | 6,353.1 | 79.2 | Normal | #1,427 of 4,560 | Credit | 79.2 | 70.4 | 0.04% | pre-registered window |
| 2025-03-31 | 2025-05-15 | 6,332.6 | 83.5 | Elevated | #1,163 of 4,536 | Credit | 83.5 | 71.5 | 0.04% | pre-registered window |
| 2025-06-30 | 2025-08-14 | 6,366.4 | 78.1 | Normal | #1,515 of 4,494 | Credit | 78.1 | 69.7 | 0.03% | pre-registered window |
| 2025-09-30 | 2025-11-14 | 6,284.2 | 79.3 | Normal | #1,490 of 4,452 | Credit | 79.3 | 76.6 | 0.03% | pre-registered window |
| 2025-12-31 | 2026-02-14 | 6,295.1 | 75.5 | Normal | #1,730 of 4,411 | Rates & run | 70.2 | 75.5 | 0.03% | after window, failure within 1 year |
| 2026-03-31 | 2026-05-15 | 6,332.5 | 78.3 | Normal | #1,521 of 4,353 | Rates & run | 64.3 | 78.3 | 0.03% | after window, failure within 1 year |
| 2026-06-30 | 2026-08-14 | 6,493.3 | 77.7 | Normal | #1,550 of 4,314 | Rates & run | 59.6 | 77.7 | 0.03% | after window, failure within 1 year |
| 2026-09-30 | 2026-11-14 | 5,915.5 | 100.0 | Critical | #1 of 4,284 | Credit | 100.0 | 86.8 | 0.14% | after window, failure within 1 year |

Best tier: **Critical**.

Loan mix in the last report before the closing (% of gross loans): Multifamily (5+ units) 89.0%, 1-4 family residential 4.2%, Commercial real estate (nonresidential) 2.1%, Commercial & industrial 0.7%, Construction & land 0.1%, Consumer 0.1%.

Percentile against all banks in that quarter (100 = highest value): equity_ratio 6.0, npl_ratio 97.8, texas_ratio 99.5, roa 0.5, nim 0.0, cost_of_funds 99.2, brokered_share 94.0, cre_to_capital 99.3, uninsured_share 52.5, asset_growth_3y 7.7.

Only banks on the FDIC failed bank list are named here (docs/SCOPE.md).
