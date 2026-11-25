# For investors and acquirers: what failed-bank assets looked like, and what they cost the FDIC

> **Informational research only, not financial or investment advice.** Everything here is historical analysis of
> public data: FDIC Call Reports, the FDIC failures table and the FDIC Resolutions Handbook. Nothing here rates,
> values or recommends any asset, bank or transaction. Any decision to bid on assets needs your own due diligence
> and professional advice.

When a bank fails, the FDIC as receiver has to turn its assets into cash for the failed bank's creditors, with the
deposit insurance fund usually the largest among them. Many of those assets are loans, and they're sold to banks
and private investors through competitive bidding, generally below their book value. This page explains how that
works, citing the [FDIC Resolutions Handbook](https://www.fdic.gov/bank-failures/resolutions-handbook.pdf) by page.
It also shows what this project's public data says about the loan books and losses of the 566 banks that failed
in 2001–2023.

## How failed-bank assets reach buyers

- **Sealed-bid auction.** "The FDIC conducts bidding through a sealed bid auction" (p. 10). Before a failure,
  qualified bidders sign a confidentiality agreement and get access to a virtual data room. That's where the
  loan-level files are, not in public data (p. 9).
- **Private investors, not only banks.** The FDIC "may market failing insured depository institution loans and/or
  other real estate owned to private investors to increase competition when the asset pools are of a significant
  size" (p. 9).
- **Bids are discounts.** In a whole-bank purchase and assumption, "assets are offered on an 'as is' discounted
  basis, and bids reflect a discount from the book value of assets" (p. 21). In a basic P&A, "optional loan pools"
  group similar assets so a bidder can price only the pools it wants (p. 21). The bidder's asset discount is a line
  in the FDIC's least-cost test (p. 12).
- **Shared loss.** In some deals the FDIC as receiver "agrees to share losses on certain types of assets (up to an
  established limit)" (p. 22). That structure was used widely in 2009–2013.
- **What the acquirer doesn't take, the receiver sells later.** In a basic P&A, "assets passing to an AI are
  generally limited to cash, cash equivalents, and marketable securities — with the remaining assets retained by
  the FDIC as receiver" (p. 21). The receivership then markets and liquidates them to achieve "maximum recoveries"
  (pp. 5, 15).

## What the public data shows (from this project)

**What failures cost the fund, by period.** The loss rate is the FDIC's estimated loss to the deposit insurance
fund ÷ the bank's assets at failure, from the FDIC failures table.

| Failures | Banks | Median loss rate | Middle half | Assets ($B) | FDIC cost ($B) |
|---|---|---|---|---|---|
| 2001–2007 | 25 | 8.5% | 4.7–22.6% | 8.4 | 0.9 |
| 2008–2012 | 465 | 23.4% | 14.2–33.3% | 680.3 | 68.0 |
| 2013–2023 | 76 | 17.4% | 8.9–25.9% | 553.9 | 37.9 |

*The FDIC's cost isn't the discount any buyer paid. It's the fund's net loss after all recoveries, and the FDIC
revises it as the receivership winds down. The 2013–2023 assets are dominated by SVB, Signature and First Republic.*

**What the loan books looked like at their last report before failure** (544 failed banks with a report in
2005–2022):

| Loan book | Median share of loans | Median noncurrent (90+ days past due or nonaccrual) |
|---|---|---|
| Construction & land development | 16% | 30.4% |
| Commercial real estate (nonfarm nonresidential) | 31% | 8.9% |
| 1–4 family residential | 23% | 8.3% |
| Commercial & industrial | 9% | 5.5% |
| Multifamily | 2% | 1.6% |
| Consumer | 1% | 0.5% |

Overall, the median failed bank had 13.3% of its loans noncurrent at its last report. Construction lending is the
standout: a typical failed bank had almost a third of that book noncurrent.

**Tools in this project for this kind of research**
- **Power BI, Bank detail page:** for any failed bank, its loan book by type (balance, noncurrent, annualized
  charge-offs, noncurrent vs Tier 1 capital) in each quarter before failure, its red flags against the rule in force,
  and its risk-score path.
- **Chat analyst:** for example, *"Show Corus Bank's loan book in 2008 Q4"*, *"Which banks cost the fund the most
  in 2010 Q2?"* or *"What loss rate did the model predict for Westsound Bank?"* Each answer links to the bank's detail
  page and to its FDIC BankFind record. Downloads of the exact rows behind the answer let you check it.
- **Loss model** (`src/severity.py`): predicts the loss rate if a bank failed, from its last report. Held-out error
  is 4.5% of assets, dollar-weighted, against 15.6% for the median baseline. It gives no estimate for banks larger
  than any failure it has seen.

## Boundaries

- **Failed banks only.** The project names and details banks only after they've failed. It doesn't rate open banks
  or point to banks that might fail. Banks that survived appear as pseudonyms, and nothing after 2023 is published
  per bank (see [SCOPE.md](SCOPE.md)). Using the risk score to target open institutions is outside what the project
  is for.
- **No loan-level data.** Individual loans, collateral, borrower payment histories and appraisals are only available
  to qualified bidders under confidentiality in the FDIC's data room. Public quarterly reports give the loan book by
  type, which is the finest public grain.
- **Book values, as reported.** Noncurrent loans and charge-offs are what the bank reported. In failing banks,
  problem loans are often under-recognized until examiners step in, so reported values understate the losses later
  realized. That's one reason loss rates run well above noncurrent ratios.

## Roadmap

- Match the FDIC's public results for loan sales and structured transactions with the loan-book data, to compare
  the discounts paid with the books' condition at failure.
- Loss rates by loan type and failure cohort, wherever the FDIC publishes asset-level recoveries.
- Formal enforcement actions (consent orders, PCA directives) as dated public events in a bank's timeline.
