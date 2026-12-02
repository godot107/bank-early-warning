# Forward test addendum: closings after the outcome cutoff

The pre-registered forward test ([FORWARD.md](FORWARD.md)) counted failures through 2026-11-24. Banks below closed later (FDIC failed bank list as of 2026-11-30). They are scored with the same frozen end-2023 model, on every report public before the closing, through the latest report fetched (2026-09-30). Reports after 2025-09-30 are outside the pre-registered window, and their outcome windows are still open, so they add no AUC, recall or calibration numbers. This is a case study, not a result.

## United Fidelity Bank, fsb (Evansville, IN), closed 2026-11-27

| Report | Public | Assets $M | Score | Tier | Rank | Lens | Credit pct | Rate pct | 1-yr PD | All banks' mean PD | Note |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2023-12-31 | 2024-02-14 | 6,353.4 | 83.0 | Elevated | #1,209 of 4,658 | Credit | 83.0 | 62.2 | 0.04% | 0.03% | pre-registered window |
| 2024-03-31 | 2024-05-15 | 6,380.8 | 57.7 | Normal | #2,729 of 4,640 | Credit | 57.7 | 52.5 | 0.03% | 0.03% | pre-registered window |
| 2024-06-30 | 2024-08-14 | 6,380.6 | 69.0 | Normal | #2,082 of 4,610 | Credit | 69.0 | 58.7 | 0.03% | 0.03% | pre-registered window |
| 2024-09-30 | 2024-11-14 | 6,386.0 | 84.1 | Elevated | #1,175 of 4,589 | Credit | 84.1 | 61.6 | 0.04% | 0.03% | pre-registered window |
| 2024-12-31 | 2025-02-14 | 6,353.1 | 79.2 | Normal | #1,427 of 4,560 | Credit | 79.2 | 70.4 | 0.04% | 0.03% | pre-registered window |
| 2025-03-31 | 2025-05-15 | 6,332.6 | 83.5 | Elevated | #1,163 of 4,536 | Credit | 83.5 | 71.5 | 0.04% | 0.03% | pre-registered window |
| 2025-06-30 | 2025-08-14 | 6,366.4 | 78.1 | Normal | #1,515 of 4,494 | Credit | 78.1 | 69.7 | 0.03% | 0.03% | pre-registered window |
| 2025-09-30 | 2025-11-14 | 6,284.2 | 79.3 | Normal | #1,490 of 4,452 | Credit | 79.3 | 76.6 | 0.03% | 0.03% | pre-registered window |
| 2025-12-31 | 2026-02-14 | 6,295.1 | 75.5 | Normal | #1,730 of 4,411 | Rates & run | 70.2 | 75.5 | 0.03% | 0.03% | after window, failure within 1 year |
| 2026-03-31 | 2026-05-15 | 6,332.5 | 78.3 | Normal | #1,521 of 4,353 | Rates & run | 64.3 | 78.3 | 0.03% | 0.03% | after window, failure within 1 year |
| 2026-06-30 | 2026-08-14 | 6,493.3 | 77.7 | Normal | #1,550 of 4,314 | Rates & run | 59.6 | 77.7 | 0.03% | 0.03% | after window, failure within 1 year |
| 2026-09-30 | 2026-11-14 | 5,915.5 | 100.0 | Critical | #1 of 4,284 | Credit | 100.0 | 86.8 | 0.14% | 0.03% | after window, failure within 1 year |

Best tier: **Critical**.

Loan mix in the last report before the closing (% of gross loans): Multifamily (5+ units) 89.0%, 1-4 family residential 4.2%, Commercial real estate (nonresidential) 2.1%, Commercial & industrial 0.7%, Construction & land 0.1%, Consumer 0.1%.

Percentile against all banks in the same quarter (100 = highest value; for roa, nim and equity_ratio a low percentile is the risky side):

| Report | equity_ratio | npl_ratio | texas_ratio | roa | nim | cost_of_funds | brokered_share | cre_to_capital | uninsured_share | asset_growth_3y |
|---|---|---|---|---|---|---|---|---|---|---|
| 2023-12-31 | 35.4 | 33.4 | 36.1 | 35.9 | 0.0 | 98.6 | 97.7 | 97.4 | 30.3 | 98.6 |
| 2024-03-31 | 45.8 | 29.2 | 30.5 | 90.3 | 0.0 | 98.8 | 97.6 | 95.7 | 22.9 | 98.6 |
| 2024-06-30 | 45.3 | 27.4 | 28.9 | 36.9 | 0.0 | 98.8 | 97.5 | 95.7 | 25.0 | 98.5 |
| 2024-09-30 | 39.5 | 60.1 | 61.1 | 7.2 | 0.0 | 98.9 | 97.4 | 96.1 | 23.9 | 98.6 |
| 2024-12-31 | 44.0 | 56.8 | 56.2 | 10.2 | 0.0 | 98.8 | 97.3 | 94.4 | 38.2 | 97.1 |
| 2025-03-31 | 42.0 | 57.4 | 57.0 | 2.2 | 0.0 | 99.1 | 97.0 | 94.6 | 33.1 | 96.0 |
| 2025-06-30 | 40.5 | 58.0 | 56.4 | 3.2 | 0.0 | 99.2 | 97.0 | 93.3 | 31.2 | 92.0 |
| 2025-09-30 | 41.8 | 66.5 | 64.7 | 4.0 | 0.0 | 99.1 | 96.5 | 93.6 | 34.7 | 79.5 |
| 2025-12-31 | 47.9 | 58.8 | 55.4 | 4.7 | 0.0 | 99.1 | 96.2 | 92.2 | 38.7 | 48.3 |
| 2026-03-31 | 46.0 | 49.4 | 47.3 | 3.7 | 0.0 | 98.9 | 94.7 | 92.2 | 42.8 | 34.0 |
| 2026-06-30 | 41.2 | 50.1 | 46.8 | 3.9 | 0.0 | 98.7 | 93.9 | 91.3 | 44.2 | 25.0 |
| 2026-09-30 | 6.0 | 97.8 | 99.5 | 0.5 | 0.0 | 99.2 | 94.0 | 99.3 | 52.5 | 7.7 |

What moved the frozen model's score: each input's contribution to the log-odds, as a difference from the median bank that quarter (positive = riskier). Inputs with |contribution| >= 0.3 in some report:

| Input | 2023-12-31 | 2024-03-31 | 2024-06-30 | 2024-09-30 | 2024-12-31 | 2025-03-31 | 2025-06-30 | 2025-09-30 | 2025-12-31 | 2026-03-31 | 2026-06-30 | 2026-09-30 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cre_share | -1.90 | -1.90 | -1.91 | -1.91 | -1.90 | -1.91 | -1.92 | -1.91 | -1.90 | -1.90 | -1.90 | -1.87 |
| htm_adjusted_equity | -1.34 | -0.90 | -1.07 | -1.06 | -1.18 | -1.21 | -1.22 | -1.15 | -0.79 | -0.92 | -1.05 | -3.22 |
| nim | -0.42 | -0.47 | -0.48 | -0.48 | -0.48 | -0.48 | -0.50 | -0.50 | -0.50 | -0.47 | -0.48 | -0.50 |
| reserve_coverage | -0.29 | -0.36 | -0.37 | -0.03 | -0.08 | -0.09 | -0.10 | -0.05 | -0.09 | -0.16 | -0.15 | +0.07 |
| nco_rate | -0.00 | +0.00 | +0.00 | -0.00 | -0.00 | +0.00 | -0.00 | -0.00 | -0.00 | +0.00 | -0.00 | +0.35 |
| texas_ratio | +0.00 | +0.00 | +0.00 | -0.00 | -0.00 | -0.00 | -0.00 | -0.00 | -0.00 | +0.00 | +0.00 | -0.77 |
| npl_ratio | -0.05 | -0.06 | -0.07 | +0.05 | +0.04 | +0.04 | +0.04 | +0.10 | +0.05 | -0.00 | +0.00 | +19.83 |
| nonaccrual_assets | +0.00 | +0.00 | +0.00 | +0.01 | +0.01 | +0.01 | +0.01 | +0.01 | +0.01 | +0.01 | +0.01 | +0.90 |
| leverage_ratio | +0.57 | +0.40 | +0.41 | +0.42 | +0.37 | +0.38 | +0.36 | +0.30 | +0.19 | +0.20 | +0.22 | +1.41 |
| equity_ratio | +0.68 | +0.19 | +0.24 | +0.45 | +0.26 | +0.35 | +0.46 | +0.36 | +0.07 | +0.18 | +0.40 | +2.70 |
| roa | +0.07 | -0.41 | +0.07 | +0.33 | +0.28 | +0.67 | +0.53 | +0.47 | +0.43 | +0.52 | +0.48 | +2.38 |
| loans_to_assets | +0.20 | +0.22 | +0.27 | +0.29 | +0.32 | +0.31 | +0.41 | +0.39 | +0.41 | +0.42 | +0.52 | +0.54 |
| brokered_share | +1.30 | +1.24 | +1.20 | +1.14 | +1.11 | +1.02 | +0.99 | +0.90 | +0.83 | +0.63 | +0.58 | +0.53 |
| cre_to_capital | +1.13 | +0.99 | +0.96 | +0.95 | +0.88 | +0.87 | +0.81 | +0.78 | +0.72 | +0.72 | +0.69 | +1.49 |
| unrealized_loss_assets | +0.63 | +0.51 | +0.76 | +0.65 | +0.99 | +1.02 | +0.92 | +1.04 | +0.85 | +0.96 | +0.83 | +1.05 |
| cost_of_funds | +1.06 | +1.11 | +1.09 | +1.08 | +1.08 | +1.00 | +0.99 | +1.02 | +1.02 | +0.89 | +0.84 | +1.01 |

Only banks on the FDIC failed bank list are named here (docs/SCOPE.md).
