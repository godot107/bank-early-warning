# Data sources

All sources are public and free. Nothing is committed: `src/fetch.py` downloads into `data/raw/`, which is
gitignored. The URLs and field list live in `src/sources.py`.

| Source | What | Notes |
|---|---|---|
| FDIC BankFind API `financials` | Quarterly Call Report data per insured institution, 2001Q1–2023Q4 (about 9,900 banks in 2001 and about 4,600 in 2023) | One call per quarter (≤10k rows). Dollar fields are in $ thousands; ratio fields are percents. Field dictionary: `risview_properties.yaml`. |
| FDIC BankFind API `failures` | Every failure and assistance transaction, 1934–2023 | `RESTYPE=FAILURE` only. Dates are m/d/Y. Names are used only for failed banks. |
| FRED | Fed funds, 2y and 10y Treasury | Context charts only, not features: they're the same for every bank in a quarter. |

Sanity check (2026-11-24): SVB (CERT 24735) at 2022-12-31 had held-to-maturity securities at an
amortized cost of $91.3B vs a fair value of $76.2B, a $15.2B hidden loss. Its AFS loss was $2.5B and its
equity $15.5B. Estimated uninsured deposits were $151.6B of $175.4B (86%). The Tier 1 leverage ratio was
8.0%, which looks well capitalized because regulatory capital for most banks excludes these losses.

## Assumptions

- Missing AFS or HTM amortized-cost/fair-value fields are treated as 0, meaning the bank reports nothing
  in that category. About 10% of rows are missing them.
- Year-to-date income fields (`EINTEXP`) are annualized by quarter number.
- The "Texas ratio" omits other real estate owned. It's an approximation.
- About 0.25% of reports have no GAAP equity figure (EQ). The dashboard's what-if math uses Tier 1 capital for those.
- Tier 1 capital in dollars is approximated as the Tier 1 leverage ratio × total assets. Tangible equity, used for the
  PCA 2% line, is approximated by Tier 1 capital.

## Possible later sources

- FFIEC CDR bulk Call Report schedules: maturity and repricing buckets for loans, which would allow a
  mark-to-market estimate of the loan book in the style of Jiang et al.
- SEC EDGAR XBRL `companyfacts` and 10-K text for listed holding companies (phase 7).
