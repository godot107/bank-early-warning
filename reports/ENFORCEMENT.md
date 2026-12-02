# Enforcement actions as an early-warning signal

Scope, feature definitions and predictions: [docs/ENFORCEMENT_SCOPE.md](../docs/ENFORCEMENT_SCOPE.md). Code: `src/enforcement.py`.

## Coverage

- OCC actions (formal agreement, cease-and-desist/consent order, safety-and-soundness order, PCA directive, capital directive): 1,736 of 2,184 matched to an FDIC cert by charter number.
- OTS orders (thrifts before 2011-07-21): 748 of 1,231 matched by OTS docket number. Only 96 have a recorded termination; the rest count as open for 3 years.
- **FDIC and Federal Reserve actions are not included.** The FDIC orders site failed TLS certificate verification and the Federal Reserve page is behind a bot challenge (phase 0 spike, 2026-12-02). State banks are therefore out. Prediction 1 can't be tested; predictions 2–5 are scored on OCC + OTS below (the OCC data had been explored before they were written, the OTS data had not).
- Universe: banks whose charter class is national bank, federal savings bank or savings association (11,761 certs, latest class; 121 matched actions belong to banks that later changed class).
- Study rows: 147,378 labeled bank-quarters of OCC- or OTS-supervised banks, 605 followed by a failure within a year (153 failed banks).
- An action counts only after its public date (issue + 60 days) and until its termination is public.

## Predictions vs results

| # | Prediction (docs/ENFORCEMENT_SCOPE.md) | Result | Held? |
|---|---|---|---|
| 1 | Banks under an order fail within a year at >= 5x the rest (FDIC/Fed banks) | not testable: FDIC/Fed data unavailable (OCC+OTS: 8.9x) | — |
| 2 | As a model feature, enforcement does NOT meet the keep rule | delta top-1% recall +0.022 (2008-12), -0.094 (2013-22) | yes |
| 3 | 'High+ OR under order' catches >= 8 points more failing bank-quarters, with <= 2x the flags | +7.1 points, 1.42x the flags | **no** |
| 4 | >= 60% of banks that get a PCA or capital directive fail | 79% of 89 | yes |
| 5 | 2008-12: High+ usually comes before the order; 2013-22: the order usually comes first | order first in 41% (2008-12) and 93% (2013-23) | yes |

## 1. Failure rate by open order

| Strongest open order | Bank-quarters | Failed within a year |
|---|---|---|
| no open order | 136,585 | 0.15% |
| formal/supervisory agreement | 5,688 | 1.51% |
| cease-and-desist / consent order | 4,896 | 5.45% |
| PCA or capital directive | 209 | 20.57% |

Under any order: 7.3% of bank-quarters, failure rate 3.67% vs 0.153% (8.9× the base rate). 66% of failing bank-quarters were under an order; 122 of 153 failed banks were under one in their final year. Escalated in the last 2 years: 10.39%. An order terminated in the last 2 years: 0.05%.

## 2. As a model feature (walk-forward 2005–2022, supervised banks)

| Era | Model AUC | + enforcement AUC | Model top-1% recall | + enforcement top-1% recall |
|---|---|---|---|---|
| pooled | 0.8256 | 0.8237 | 0.2396 | 0.2448 |
| 2005-07 | 0.4897 | 0.5033 | 0.2121 | 0.1212 |
| 2008-12 | 0.8022 | 0.8091 | 0.1837 | 0.2061 |
| 2013-22 | 0.9632 | 0.9582 | 0.7736 | 0.6792 |

Keep rule (top-1% recall +0.03 in both 2008–12 and 2013–22): **not met** (Δ +0.022 and -0.094).

## 3. As a separate flag beside the tier

High+ = the dashboard's risk score ≥ 95 (top 5% of all banks in the quarter, walk-forward).

| Era | High+ flags | High+ catches | High+ OR under order flags | ...catches | Caught only by the order |
|---|---|---|---|---|---|
| 2005-07 | 17.5% | 48% | 20.7% | 58% | 3 of 33 |
| 2008-12 | 16.2% | 77% | 25.1% | 85% | 37 of 490 |
| 2013-22 | 10.0% | 91% | 14.9% | 92% | 1 of 53 |
| pooled | 13.8% | 77% | 19.6% | 84% | 41 of 576 |

## 4. Which came first: the order or the High+ tier?

Failed supervised banks, looking at the 3 years before failure.

| Failures | Banks | Had an order | Reached High+ | Neither | Order came first | Median days order before High+ | Median lead: order | Median lead: High+ |
|---|---|---|---|---|---|---|---|---|
| 2008-12 | 127 | 113 | 119 | 5 | 41% | -90 | 356 | 525 |
| 2013-23 | 16 | 15 | 15 | 1 | 93% | 120 | 1096 | 936 |
| 2006-07 | 1 | 1 | 1 | 0 | 0% | -782 | 266 | 1048 |

## 5. How orders end (resolving vs deteriorating)

- OCC orders issued 2001–2021: 1,052. Terminated: 929 (median 2.2 years, IQR 1.5–3.4). Ended in the bank's failure: 121 (median 0.8 years after the order). Some terminations follow a merger rather than a recovery.
- Banks with orders (OCC + OTS): 874. Escalated to a stronger order: 181, of which 48% failed vs 9% of the rest.
- Received a PCA or capital directive: 89, of which 79% failed.

## 6. Sensitivity

| Variant | Under-order fail rate | Lift | Screen flags | Screen catches |
|---|---|---|---|---|
| 30 | 3.80% | 9.3× | 19.6% | 85% |
| 60 | 3.67% | 8.9× | 19.6% | 84% |
| 90 | 3.59% | 8.7× | 19.6% | 83% |
| 60_without_compliance_only | 3.67% | 8.9× | 19.6% | 84% |

(Variants: public lag 30 / 60 / 90 days; 60 days without compliance-only OCC actions such as BSA or consumer.)

## 7. Forward check (frozen end-2023 risk score, reports 2023Q4–2025Q3)

Supervised banks, 7,683 bank-quarters, 9 followed by a failure within a year (outcomes as of 2026-11-30). High+ flags 8.0% and catches 22%; High+ OR under order flags 11.9% and catches 22%. Bank-quarters under an order failed within a year at 0.52%.

| Failed bank (OCC/OTS-supervised) | Failed | First public order | Strongest order | Best tier 2023Q4–2025Q3 |
|---|---|---|---|---|
| FIRST NB OF LINDSAY | 2024-10-18 | — | — | Normal |
| SANTA ANNA NATIONAL BANK | 2025-06-27 | — | — | Elevated |
| KENTLAND FS&LA | 2026-07-10 | 2023-06-09 | cease-and-desist / consent order | Critical |
| United Fidelity Bank, fsb | 2026-11-27 | 2023-12-30 | PCA or capital directive | Elevated |

United Fidelity Bank, fsb motivated this study, so it is shown as a case and not counted as a success.

## 8. Case: United Fidelity Bank, fsb against its order's minimums

OCC consent order 2023-10-31 (AA-CE-2023-40); PCA directives 2026-09-17 and 2026-09-29. Minimums from the order: leverage ≥ 9%, total capital ≥ 12%; brokered deposits restricted.

| Report | Leverage % | Total capital % | Brokered % of deposits | Multifamily / capital | Nonaccrual % of loans | Equity $M |
|---|---|---|---|---|---|---|
| 2023-09-30 | 7.97 | 12.14 | 45.33 | 6.16 | 0.07 | 496.39 |
| 2023-12-31 | 8.43 | 12.68 | 45.93 | 5.65 | 0.12 | 545.52 |
| 2024-03-31 | 9.05 | — | 43.79 | 5.21 | 0.09 | 591.71 |
| 2024-06-30 | 9.11 | — | 42.19 | 5.15 | 0.09 | 595.39 |
| 2024-09-30 | 9.14 | — | 40.16 | 5.0 | 0.55 | 600.22 |
| 2024-12-31 | 9.24 | — | 39.16 | 4.87 | 0.49 | 597.14 |
| 2025-03-31 | 9.33 | — | 36.16 | 4.77 | 0.53 | 599.08 |
| 2025-06-30 | 9.48 | — | 34.93 | 4.63 | 0.58 | 604.46 |
| 2025-09-30 | 9.77 | — | 31.67 | 4.5 | 0.82 | 621.79 |
| 2025-12-31 | 10.08 | 15.02 | 29.17 | 4.31 | 0.63 | 648.77 |
| 2026-03-31 | 10.13 | 14.97 | 22.39 | 4.32 | 0.47 | 643.87 |
| 2026-06-30 | 10.16 | 15.09 | 20.52 | 4.21 | 0.49 | 652.53 |
| 2026-09-30 | 5.82 | 7.26 | 18.74 | 6.87 | 70.63 | 389.67 |

Every public measure the order set moved the right way until the 2026 Q3 report. Earnings (negative net interest margin, negative ROA) did not, so the added capital did not come from profits. A tracker built on public data would have shown capital and funding improving and earnings not.

Only failed banks are named. Banks under orders that did not fail appear in totals only (docs/SCOPE.md).
