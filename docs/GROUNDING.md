# Grounding check (2026-11-24)

These checks compare the project's facts and labels with what the FDIC and the cited research publish.

| Check | Result |
|---|---|
| Failure labels vs the FDIC Failed Bank List CSV (`fdic.gov/bank-failures/download-data.csv`, separate from the API we use) | **566 = 566** failures for 2001–2023. All certificate numbers and all closing dates match, and every year's count matches. |
| Failed banks with Call Report rows in the panel | 564 of 566. The two missing banks, Malta National Bank (closed 2001-05-03) and First Alliance Bank & Trust (2001-02-02), failed before their first 2001 report became public. They are excluded by design. |
| SVB's 2022 Q4 size vs the FDIC press release of 2023-03-10 | The press release says "approximately $209.0 billion in total assets and about $175.4 billion in total deposits". Our data has $209,000M and $175,000M (3 significant figures). Matches. |
| Azure SQL vs local outputs | Row counts are identical (bank_quarter 494,973; flag 184,801; kpi 14; passage 989). The date range is 2005-03-31 to 2022-12-31. 0 non-failed rows carry a real name, and 544 failed banks are named. |
| Indicator thresholds vs source text | PCA 2%/4%/5%, the 45-day capital restoration plan, and the CRE 100% / 300% + 50% in 36 months all match the statute, the FDIC manual and the 2006 guidance PDF (`docs/INDICATORS.md`). |
| SVB uninsured share: ours 86.4% vs 92.5% in Jiang et al. (p.4) | **Discrepancy, now explained.** `DEPUNINS` covers domestic offices only. We divided it by total deposits (`DEP`, which includes $13.9B of foreign-office deposits). Uninsured ÷ domestic deposits = 93.9%. Counting foreign deposits as uninsured (they are not FDIC-insured) gives (151.6 + 13.9) ÷ 175.4 = 94.4%. **Fix pending:** `uninsured_share = (DEPUNINS + DEPFOR) / DEP`. This raises the share for banks with foreign offices, mostly the largest ones. |

## Claims that remain caveats rather than facts

- The rates-and-run lens describes a mechanism that was understood after March 2023 (hindsight).
- Tier 1 capital stands in for tangible equity on the PCA 2% line. Tier 1 dollars ≈ the leverage ratio × total assets.
- What-if losses use one duration for every bank's securities. Real durations vary, and loans aren't marked to market.
