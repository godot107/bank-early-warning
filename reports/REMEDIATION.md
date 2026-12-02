# Remediation playbook: what Critical-tier banks did next, and how it ended

Code: `src/remediation.py`. Each bank's **first** quarter in the Critical tier (riskiest 1% that quarter), 2005–2021, compared with its report about a year later (or its last report if it failed or left the data sooner). Steps are the bank actions in the sourced catalog (`src/kpis.py`) that the chat analyst's plans are built from. **Descriptive, not causal:** banks that could raise capital were often healthier to begin with. Rates on fewer than 20 banks are not shown. Aggregates only; no bank is named.

Entries: 1814 banks (2005-12: 1155, 2013-21: 659). With a follow-up report: 1699. Median follow-up: 365 days (failed banks: 274).

## Playbook in brief

For each situation: the **recovery marker** (raising capital or returning to profit; close to an outcome, since a recapitalized, profitable bank rarely fails) and the **action management controls** that were most associated with not failing; how many banks managed each; and steps that banks which later failed took *more* often (usually forced, not a path out).

| Situation | Banks | Failed | Recovery marker: managed it, failed if yes / no | Best controllable action: managed it, failed if yes / no | Taken more by banks that failed |
|---|---|---|---|---|---|
| Capital below a PCA line | 237 | 64% | Return to profit (ROA > 0 a year later): 11%, 20% / 71% | Replace brokered deposits (share down 25%+): 44%, 57% / 88% | Build reserves (reserves / loans up) |
| Bad loans exceed capital + reserves | 331 | 62% | Return to profit (ROA > 0 a year later): 8%, 16% / 68% | Cut commercial real estate loans (dollars down 10%+): 35%, 46% / 75% | Build reserves (reserves / loans up) |
| High noncurrent loans | 650 | 39% | Return to profit (ROA > 0 a year later): 14%, 11% / 55% | Cut commercial real estate loans (dollars down 10%+): 35%, 43% / 64% | Shrink the balance sheet (assets down 5%+); Build reserves (reserves / loans up) |
| Construction concentration | 375 | 53% | Return to profit (ROA > 0 a year later): 11%, 12% / 67% | Replace brokered deposits (share down 25%+): 43%, 49% / 73% | Shrink the balance sheet (assets down 5%+); Build reserves (reserves / loans up) |
| Commercial real estate concentration | 120 | 38% | Raise capital (Tier 1 dollars up 5%+): 42%, 4% / 64% | Cut construction loans (dollars down 25%+): 40%, 40% / 61% | Shrink the balance sheet (assets down 5%+); Build reserves (reserves / loans up) |
| Heavy brokered funding | 398 | 34% | Return to profit (ROA > 0 a year later): 16%, 9% / 65% | Cut construction loans (dollars down 25%+): 33%, 52% / 68% | Shrink the balance sheet (assets down 5%+); Build reserves (reserves / loans up) |
| Rate losses or runnable deposits | 481 | 14% | Return to profit (ROA > 0 a year later): 24%, 10% / 46% | Cut commercial real estate loans (dollars down 10%+): 16%, 15% / 41% | Shrink the balance sheet (assets down 5%+); Cut construction loans (dollars down 25%+); Build reserves (reserves / loans up) |
| Losing money | 689 | 38% | Return to profit (ROA > 0 a year later): 23%, 8% / 47% | Replace brokered deposits (share down 25%+): 46%, 43% / 67% | Shrink the balance sheet (assets down 5%+); Build reserves (reserves / loans up) |

## 1. Did the catalog's steps happen?

Share of banks that took each step, by how they ended up.

| Step | Failed | Merged or closed without failing | Still open at end-2022 | All |
|---|---|---|---|---|
| Raise capital (Tier 1 dollars up 5%+) | 11% (n=297) | 37% (n=556) | 48% (n=846) | 38% (n=1699) |
| Return to profit (ROA > 0 a year later) | 5% (n=261) | 25% (n=221) | 44% (n=206) | 23% (n=688) |
| Shrink the balance sheet (assets down 5%+) | 65% (n=297) | 34% (n=556) | 20% (n=846) | 32% (n=1699) |
| Cut construction loans (dollars down 25%+) | 31% (n=200) | 33% (n=94) | 36% (n=81) | 32% (n=375) |
| Cut commercial real estate loans (dollars down 10%+) | 26% (n=229) | 32% (n=162) | 27% (n=188) | 28% (n=579) |
| Replace brokered deposits (share down 25%+) | 35% (n=137) | 41% (n=113) | 42% (n=148) | 39% (n=398) |
| Build reserves (reserves / loans up) | 61% (n=297) | 43% (n=556) | 47% (n=846) | 48% (n=1699) |

## 2. Supervisors (OCC/OTS-supervised banks only)

Of 594 banks entering Critical: 22% were already under a public order and 13% got a new one within a year. Banks that later failed: 62% already under an order (103 banks); banks that did not: 14% (491 banks). FDIC- and Fed-supervised banks are not covered (reports/ENFORCEMENT.md).

## 3. Playbook by situation

For each situation (red flags on the entry report; a bank can be in several): how banks in it ended up, the catalog's bank actions, and each option with how often it was taken and how those banks ended up against banks in the same situation that did not take it.

### Capital below a PCA line (237 banks)

Ended: failed 64%, merged or closed without failing 22%, still open at end-2022 15%.

Catalog bank actions: Find an acquirer or new capital immediately; the window is measured in weeks. / Raise capital or shed risk-weighted assets; submit a credible capital plan. / Raise capital, add to reserves only where justified, shrink risk-weighted assets. / Raise capital, shrink the balance sheet, stop dividends, submit a credible capital plan. / Raise common equity; retain all earnings. / Recapitalize or find a merger partner now; expect board and management changes. / Recapitalize or merge. / Recapitalize or merge; the bank is one step from the critically undercapitalized line.

| Option | Took it | Failed if taken | Failed if not | Merged if taken | Still open if taken | Still open if not |
|---|---|---|---|---|---|---|
| Raise capital (Tier 1 dollars up 5%+) | 19% of 237 | 27% | 72% | 33% | 40% | 9% |
| Return to profit (ROA > 0 a year later) | 11% of 228 | 20% | 71% | 32% | 48% | 10% |
| Shrink the balance sheet (assets down 5%+) | 68% of 237 | 63% | 65% | 23% | 14% | 16% |
| Cut construction loans (dollars down 25%+) | 32% of 165 | 57% | 78% | 24% | 19% | 7% |
| Cut commercial real estate loans (dollars down 10%+) | 34% of 210 | 49% | 75% | 28% | 24% | 10% |
| Replace brokered deposits (share down 25%+) | 44% of 85 | 57% | 88% | 27% | 16% | 2% |
| Build reserves (reserves / loans up) | 53% of 237 | 72% | 55% | 19% | 9% | 21% |

### Bad loans exceed capital + reserves (331 banks)

Ended: failed 62%, merged or closed without failing 23%, still open at end-2022 14%.

Catalog bank actions: Build reserves, work out or sell problem loans, stop new lending in the stressed segment.

| Option | Took it | Failed if taken | Failed if not | Merged if taken | Still open if taken | Still open if not |
|---|---|---|---|---|---|---|
| Raise capital (Tier 1 dollars up 5%+) | 13% of 331 | 23% | 68% | 37% | 40% | 11% |
| Return to profit (ROA > 0 a year later) | 8% of 315 | 16% | 68% | 32% | 52% | 10% |
| Shrink the balance sheet (assets down 5%+) | 70% of 331 | 62% | 64% | 24% | 15% | 14% |
| Cut construction loans (dollars down 25%+) | 33% of 240 | 58% | 74% | 28% | 14% | 9% |
| Cut commercial real estate loans (dollars down 10%+) | 35% of 292 | 46% | 75% | 31% | 24% | 8% |
| Replace brokered deposits (share down 25%+) | 47% of 139 | 55% | 85% | 26% | 18% | 3% |
| Build reserves (reserves / loans up) | 54% of 331 | 70% | 54% | 19% | 11% | 18% |

### High noncurrent loans (650 banks)

Ended: failed 39%, merged or closed without failing 29%, still open at end-2022 32%.

Catalog bank actions: Strengthen collections and workout staff; reassess the reserve.

| Option | Took it | Failed if taken | Failed if not | Merged if taken | Still open if taken | Still open if not |
|---|---|---|---|---|---|---|
| Raise capital (Tier 1 dollars up 5%+) | 20% of 650 | 12% | 46% | 35% | 54% | 26% |
| Return to profit (ROA > 0 a year later) | 14% of 497 | 11% | 55% | 35% | 54% | 18% |
| Shrink the balance sheet (assets down 5%+) | 58% of 650 | 47% | 29% | 30% | 23% | 43% |
| Cut construction loans (dollars down 25%+) | 34% of 298 | 54% | 66% | 27% | 19% | 14% |
| Cut commercial real estate loans (dollars down 10%+) | 35% of 374 | 43% | 64% | 31% | 26% | 16% |
| Replace brokered deposits (share down 25%+) | 43% of 231 | 46% | 60% | 31% | 23% | 21% |
| Build reserves (reserves / loans up) | 52% of 650 | 46% | 32% | 24% | 30% | 33% |

### Construction concentration (375 banks)

Ended: failed 53%, merged or closed without failing 25%, still open at end-2022 22%.

Catalog bank actions: Set concentration limits, stress-test the portfolio, slow new construction lending.

| Option | Took it | Failed if taken | Failed if not | Merged if taken | Still open if taken | Still open if not |
|---|---|---|---|---|---|---|
| Raise capital (Tier 1 dollars up 5%+) | 24% of 375 | 16% | 65% | 39% | 46% | 14% |
| Return to profit (ROA > 0 a year later) | 11% of 304 | 12% | 67% | 42% | 46% | 12% |
| Shrink the balance sheet (assets down 5%+) | 60% of 375 | 58% | 46% | 23% | 19% | 26% |
| Cut construction loans (dollars down 25%+) | 32% of 375 | 51% | 55% | 25% | 24% | 21% |
| Cut commercial real estate loans (dollars down 10%+) | 29% of 333 | 39% | 62% | 35% | 26% | 18% |
| Replace brokered deposits (share down 25%+) | 43% of 164 | 49% | 73% | 28% | 22% | 14% |
| Build reserves (reserves / loans up) | 51% of 375 | 59% | 47% | 20% | 20% | 23% |

### Commercial real estate concentration (120 banks)

Ended: failed 38%, merged or closed without failing 25%, still open at end-2022 37%.

Catalog bank actions: Diversify, sell participations, hold more capital against the concentration.

| Option | Took it | Failed if taken | Failed if not | Merged if taken | Still open if taken | Still open if not |
|---|---|---|---|---|---|---|
| Raise capital (Tier 1 dollars up 5%+) | 42% of 120 | 4% | 64% | 31% | 65% | 16% |
| Return to profit (ROA > 0 a year later) | 10% of 71 | — | 62% | — | — | 17% |
| Shrink the balance sheet (assets down 5%+) | 46% of 120 | 58% | 22% | 27% | 14% | 55% |
| Cut construction loans (dollars down 25%+) | 40% of 76 | 40% | 61% | 20% | 40% | 22% |
| Cut commercial real estate loans (dollars down 10%+) | 21% of 120 | 28% | 41% | 36% | 36% | 37% |
| Replace brokered deposits (share down 25%+) | 48% of 58 | 43% | 60% | 25% | 32% | 30% |
| Build reserves (reserves / loans up) | 49% of 120 | 48% | 30% | 20% | 32% | 41% |

### Heavy brokered funding (398 banks)

Ended: failed 34%, merged or closed without failing 28%, still open at end-2022 37%.

Catalog bank actions: Replace hot money with core deposits; build a contingency funding plan.

| Option | Took it | Failed if taken | Failed if not | Merged if taken | Still open if taken | Still open if not |
|---|---|---|---|---|---|---|
| Raise capital (Tier 1 dollars up 5%+) | 34% of 398 | 9% | 48% | 35% | 57% | 27% |
| Return to profit (ROA > 0 a year later) | 16% of 217 | 9% | 65% | 40% | 51% | 12% |
| Shrink the balance sheet (assets down 5%+) | 46% of 398 | 51% | 20% | 30% | 18% | 53% |
| Cut construction loans (dollars down 25%+) | 33% of 164 | 52% | 68% | 30% | 18% | 17% |
| Cut commercial real estate loans (dollars down 10%+) | 29% of 196 | 46% | 59% | 32% | 21% | 22% |
| Replace brokered deposits (share down 25%+) | 39% of 398 | 31% | 37% | 30% | 40% | 36% |
| Build reserves (reserves / loans up) | 56% of 398 | 38% | 30% | 27% | 35% | 40% |

### Rate losses or runnable deposits (481 banks)

Ended: failed 14%, merged or closed without failing 39%, still open at end-2022 47%.

Catalog bank actions: Diversify depositors, pre-position collateral at the Federal Reserve and FHLB, test the plan. / Hedge rate risk, shorten securities duration, raise capital before losses are realized. / Hold more liquid assets or pledge collateral for borrowing capacity. / Raise capital and secure contingent funding before depositors notice.

| Option | Took it | Failed if taken | Failed if not | Merged if taken | Still open if taken | Still open if not |
|---|---|---|---|---|---|---|
| Raise capital (Tier 1 dollars up 5%+) | 44% of 481 | 6% | 20% | 37% | 58% | 39% |
| Return to profit (ROA > 0 a year later) | 24% of 123 | 10% | 46% | 52% | 38% | 16% |
| Shrink the balance sheet (assets down 5%+) | 25% of 481 | 27% | 10% | 38% | 35% | 51% |
| Cut construction loans (dollars down 25%+) | 28% of 102 | 55% | 38% | 28% | 17% | 26% |
| Cut commercial real estate loans (dollars down 10%+) | 16% of 127 | 15% | 41% | 40% | 45% | 30% |
| Replace brokered deposits (share down 25%+) | 36% of 110 | 33% | 37% | 28% | 38% | 32% |
| Build reserves (reserves / loans up) | 51% of 481 | 18% | 10% | 38% | 44% | 50% |

### Losing money (689 banks)

Ended: failed 38%, merged or closed without failing 32%, still open at end-2022 30%.

Catalog bank actions: Cut costs, reprice loans and deposits, stop dividends to preserve capital.

| Option | Took it | Failed if taken | Failed if not | Merged if taken | Still open if taken | Still open if not |
|---|---|---|---|---|---|---|
| Raise capital (Tier 1 dollars up 5%+) | 22% of 689 | 12% | 45% | 36% | 52% | 24% |
| Return to profit (ROA > 0 a year later) | 23% of 688 | 8% | 47% | 35% | 57% | 22% |
| Shrink the balance sheet (assets down 5%+) | 59% of 689 | 45% | 28% | 32% | 24% | 40% |
| Cut construction loans (dollars down 25%+) | 36% of 304 | 52% | 66% | 26% | 23% | 12% |
| Cut commercial real estate loans (dollars down 10%+) | 37% of 391 | 42% | 62% | 32% | 26% | 18% |
| Replace brokered deposits (share down 25%+) | 46% of 217 | 43% | 67% | 30% | 26% | 12% |
| Build reserves (reserves / loans up) | 51% of 689 | 45% | 31% | 28% | 27% | 33% |

## How to read it

- Building reserves shows up more at banks that failed because their losses were larger: reserves follow losses. The step is still required; it just isn't a sign of recovery.
- A step that failed banks took *more* often (shrinking) is usually forced: loans running off, assets sold, brokered funding no longer allowed. It is not a recovery path on its own.
- "Merged or closed without failing" includes rescue sales (the catalog's "find an acquirer") and ordinary mergers; public data can't tell them apart.
- Failed banks have shorter follow-up, so some steps had less time to show.
- What decided most outcomes, whether investors would put in capital, is not in any Call Report.

No bank is named in this report (docs/SCOPE.md).
