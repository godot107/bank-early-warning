# Dashboard and analyst chat

The dashboard is one Power BI page, **"Which banks looked most at risk, why, and what would help?"**, plus a chat
analyst (a Foundry agent) linked from the page. Both read the same Azure SQL tables (schema `ews`).

## The page (top to bottom)

| Area | What it shows | Built from |
|---|---|---|
| Slicers | Report quarter (2005 Q1–2022 Q4) and state, plus five what-if inputs: rate rise (bp), securities duration (yrs), % of uninsured deposits that leave, % of loans that default, loss given default | `bank_quarter` columns; small disconnected parameter tables |
| Cards | Banks reporting; banks in the Critical tier and how many of those failed within a year (blank for 2022, whose year runs past the study); under the scenario: banks at or below 2% capital, banks that can't cover the run, their assets, and total losses | DAX measures |
| Top 5 table | The five riskiest banks that quarter: score, tier, lens (credit or rates & run), the model's two main reasons, the worst red flag, the defaulted loans that would push the bank to the 2% line, and what happened | `rank_in_quarter ≤ 5` |
| Red-flag bar chart | Which indicators the Critical and High banks breached | `flag` → `indicator` |
| Remediation table | For the flags shown (click a top-5 row to focus on one bank): basis, CAMELS component, the typical supervisory step, and what the bank can do | `src/kpis.py` catalog |
| Scenario table | The weakest banks under the chosen what-if, lowest capital first, with status and run shortfall | DAX measures |

## Definitions

- **Risk score (0–100).** The worse of two within-quarter percentiles. The first is a walk-forward logistic
  regression on 28 ratios, trained only on failures already known at the time. The second is the "rates & run"
  lens: unrealized securities losses ÷ equity × uninsured share of deposits. Tiers: Critical = top 1%, High = top
  5%, Elevated = top 20%.
- **Reasons.** The model's top 3 drivers for that bank (coefficient × standardized value, positive only), plus
  red-flag indicators (`docs/INDICATORS.md`).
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

`src/agent.py` is the Foundry agent `bank-risk-analyst` (gpt-4.1-mini). It has 9 fixed read-only queries,
including `scenario`, which runs the same math as the page in SQL, plus full-text search over 989 passages of
guidance (`src/guidance.py`). Every quote and every figure in an answer is checked against the tool results, and
the page shows the result. Sign-in uses Entra ID, with a cap of 30 questions per person per day. Each answer
costs about $0.002.
