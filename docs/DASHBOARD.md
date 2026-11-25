# Dashboard and analyst chat

The dashboard is a Power BI report with two pages: **"Which banks looked most at risk, why, and what would help?"**
and a **Bank detail** drill-down. A chat analyst (a Foundry agent) is linked from both. All of them read the same
Azure SQL tables (schema `ews`).

## The page (top to bottom)

| Area | What it shows | Built from |
|---|---|---|
| Slicers | Report quarter (2005 Q1–2022 Q4) and state, plus five what-if inputs: rate rise (bp), securities duration (yrs), % of uninsured deposits that leave, % of loans that default, loss given default | `bank_quarter` columns; small disconnected parameter tables |
| Cards | Banks reporting; banks in the Critical tier and how many of those failed within a year (blank for 2022, whose year runs past the study); expected failures next year (calibrated); expected cost to the insurance fund; under the scenario, banks at or below 2% capital and banks that can't cover the run | DAX measures |
| Expected-cost table | Top 5 banks by expected cost to the insurance fund (where supervisory attention protects the most money) | `rank_expected_loss ≤ 5` |
| Top 5 table | The five riskiest banks that quarter: score, tier, lens (credit or rates & run), the model's two main reasons, the worst red flag, the defaulted loans that would push the bank to the 2% line, and what happened | `rank_in_quarter ≤ 5` |
| Remediation table | For the flags shown (click a top-5 row to focus on one bank): basis, CAMELS component, the typical supervisory step, and what the bank can do | `src/kpis.py` catalog |
| Scenario table | The weakest banks under the chosen what-if, lowest capital first, with status and run shortfall | DAX measures |
| Detail links | The Top 5 and expected-cost tables have a link icon that opens the bank's detail page, filtered by URL | `bank_quarter.detail_url` (top 25 per quarter) |

## The Bank detail page

| Area | What it shows |
|---|---|
| Slicers | Bank (searchable) and quarter. A link from the chat or a Top 5 table sets both through URL filters (`bank_quarter/bank_key`, `detail_quarter/quarter`) |
| Cards | Bank, quarter shown, outcome, risk score, tier, failure probability, Tier 1 leverage, defaulted loans that would take capital to 2% |
| Loan book | Construction, CRE, multifamily, 1–4 family, C&I and consumer loans: balance, noncurrent, noncurrent %, annualized charge-off rate, noncurrent ÷ Tier 1 capital, worst first. Call Reports are the finest public grain; loan-level files exist only in the FDIC's confidential data room |
| Risk score over time | Every quarter the bank reported |
| Red flags | Each flag with the bank's value and the threshold in force on that date (the PCA risk-based lines moved in 2015), CAMELS component, supervisory step and bank action |
| Quarter by quarter | Score, tier, rank, leverage, noncurrent loans, Texas ratio |

## Definitions

- **Risk score (0–100).** The worse of two within-quarter percentiles. The first is a walk-forward logistic
  regression on 28 ratios, trained only on failures already known at the time. The second is the "rates & run"
  lens: unrealized securities losses ÷ equity × uninsured share of deposits. Tiers: Critical = top 1%, High = top
  5%, Elevated = top 20%.
- **Reasons.** The model's top 3 drivers for that bank (coefficient × standardized value, positive only), plus
  red-flag indicators (`docs/INDICATORS.md`).
- **Failure probability (1 year).** The credit model's log-odds, converted to a probability by Platt scaling on
  the model's *own earlier out-of-sample record*: outcomes resolved in the last 3 years (`pd_recent`). That window
  was chosen over all-history on 2005–2012 only (Brier 0.00684 vs 0.00711). On 2013–2022 the expected
  bank-quarter failures are 349 vs 215 observed (all-history: 635), with a similar Brier score. Scores outside
  the calibration range are clamped. Known limits: it lags regime shifts (2008 onset under-predicted), and it
  excludes the rates-and-run lens (no such failures existed to calibrate on), so it understates 2023-style risk.
  It also reads 2022's negative equity from bond losses as credit insolvency.
- **Expected cost to the insurance fund.** Failure probability × assets × predicted loss rate if the bank failed
  (`src/severity.py`). The loss rate comes from ridge regression on failed banks' last reports against the FDIC's
  published loss estimate. It was chosen by leave-one-year-out on ≤2010 failures. On 2011–2023 failures the
  dollar-weighted error is 4.5% of assets, against 15.6% for the median baseline. Inputs are clamped to the
  training range, and banks larger than any failure the model had seen get **no estimate** ("outside the range of
  past failures"). Check against reality (average quarter, $B): 2010 5.9 vs 7.1 actual, 2011 2.8 vs 3.1,
  2013 0.9 vs 0.7. It misses the 2007–09 onset and 2022 (SVB), both honest limits.
- **Defaulted loans to fail.** The loss that takes Tier 1 capital to 2% of assets, ÷ loss given default. It uses
  the exact formula L = (T1 − 0.02·A) / 0.98, because a loss shrinks assets as well as capital.
- **Scenario capital ratio.** (equity − hidden HTM losses − securities × duration × rate rise − loans × default
  rate × LGD) ÷ (assets − the same losses). This is a market-value view: GAAP equity already includes AFS losses.
- **Cannot cover the run.** Uninsured deposits × run % > cash + securities at the shocked market value. It assumes
  securities can be sold at market value, which is optimistic.
- **2% line.** Prompt Corrective Action "critically undercapitalized" is tangible equity ≤ 2% of assets. At that
  point the law requires a receivership decision within 90 days. Tier 1 capital stands in for tangible equity.

## Privacy and scope

Banks that failed are named. Every other bank appears as a stable pseudonym from a keyed hash, with the key in
`private/`, untracked. Certificate numbers for those banks never leave `src/score.py`, and money is rounded to 3
significant figures. Some re-identification risk remains, for example by matching exact ratios against public
BankFind data. That's why the page and the chat present the study as historical and never as a current rating.

## Chat analyst

`src/agent.py` is the Foundry agent `bank-risk-analyst` (gpt-4.1-mini). It has 12 fixed read-only queries and
functions, plus full-text search over 1,191 passages from 20 guidance sources (`src/guidance.py`). They include:
- `scenario`, which runs the same math as the page in SQL;
- `remediation_plan`, which returns the flags, the loan book by type and the capital needed to reach 4% and 5%.

Every bank row a tool returns carries its detail-page link (and its BankFind record if it failed), built from the
stored key, never by the model. Every quote, figure and URL in an answer is checked against the tool results. The
page makes only verified links clickable and offers the evidence as CSV or JSON. Chat history is kept server-side, so a client can't forge earlier answers
(`docs/SECURITY.md`). Sign-in uses Entra ID, with a cap of 30 questions per person per day. Each answer
costs about $0.002.
