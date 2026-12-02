# What we learned

Findings about banks, surprises in the data, and the engineering and AI lessons. Each one says what happened, what
we changed, and where the fix lives.

## About bank failures

- **The 2008 playbook looked in the wrong place in 2023.** On its last report before failing, the credit model
  ranked Silicon Valley Bank **#3,746 of 4,773**, among the safer banks: few bad loans and an 8% leverage ratio.
  The risk was about $15B of unrealized losses on held-to-maturity bonds, close to its $15.5B of equity, plus 94%
  uninsured deposits. A rule written for that mechanism ranks it #70. That rule is labeled as hindsight, because
  the mechanism was understood only after March 2023.
- **The forward test kept us honest.** With the model frozen at the end of 2023, 7 of the 10 banks that failed in
  2024–2026 reached the Critical tier first. Republic First was flagged by the rates-and-run lens 72 days before it
  failed. But the combined AUC was 0.79 against a pre-registered 0.85, and the calibrated probability under-predicted
  by half. **A ranking survives a regime change; a probability doesn't.**
- **The loan book tells the story.** At Corus Bank's 2008 Q4 report, $3.51B of its $4.05B in loans were construction
  loans, $1.74B of them noncurrent, against $602M of Tier 1 capital. Across 544 failed banks, the median construction
  book was 30% noncurrent at the last report, and the median failure cost the fund 23% of assets in 2008–2012.
- **Some failures are invisible in public numbers until the end.** United Fidelity Bank (2026) reported $121K of
  nonaccrual multifamily loans on a $3.1B book for two years, then $2.14B in its last report. It was under a public
  OCC consent order since 2023 and met the order's capital targets. The model saw what was unusual (expensive and
  brokered funding, bond losses, real estate relative to capital: +5.3 log-odds vs the median bank), but overlapping
  inputs with counterintuitive weights (real-estate share of loans, capital after bond losses: -3.6) cancelled most of
  it, so it stayed at Elevated. Read a model's per-input contributions before explaining a miss in words. Public data can show a bank is under an order and
  whether its earnings are recovering; it can't show what examiners see in the loan files. Enforcement orders work
  best as a separate flag (84% vs 77% of failures caught), not as a model feature (reports/ENFORCEMENT.md).
- **The remediation playbook is real, but it can't say what's feasible.** Of 1,814 banks entering the Critical
  tier, banks that stayed open raised capital or got back to profit far more often (44–48%, against 5–11% of banks
  that failed). Shrinking was mostly forced: 65% of failed banks shrank. Steps from a sourced catalog are the
  right steps; what decided outcomes (would investors put money in?) isn't in public data (reports/REMEDIATION.md).
- **Check what a join key really means.** BankFind's `DOCKET` (the OTS docket number) is also filled for thousands of
  state banks, so using it to define "OTS-supervised" quietly doubled the universe. The charter class (`BKCLASS`) fixed it.
- **Simple rules hold up.** The Texas ratio (bad loans ÷ capital + reserves) needs no training. It caught 43% of
  2008–2012 failures in its riskiest 1%, more than either model.
- **Capital isn't the only closing trigger.** SVB was closed with positive book capital, under 12 U.S.C. 1821(c)(5)'s
  liquidity-insolvency ground. So the guidance library includes the statute, not only the PCA thresholds.

## Data surprises

- **"Uninsured deposits" in the Call Report means domestic offices only.** SVB also held foreign-office deposits,
  which are never FDIC-insured. Adding them moved its uninsured share from 86% to 94% and its rank from #112 to #97.
  (`src/panel.py`, [GROUNDING.md](GROUNDING.md))
- **Negative equity looked "safe".** A ratio like bad loans ÷ capital flips sign when capital goes negative, so the
  most insolvent banks scored as the healthiest. Ratios are now capped at their riskiest value when capital ≤ 0.
- **Zero-cost failures are real.** Washington Mutual cost the insurance fund $0. An early version dropped zero-cost
  failures as bad data, which biased the loss model upward. They're kept now.
- **The model shouldn't extrapolate.** A $1 trillion bank came out with a $124B "expected loss". Banks larger than
  any failure the model has seen now get no estimate.
- **The FDIC's own sources disagree for a while.** The API failures table ran two months behind the published failed
  bank list, missing Tioga-Franklin Savings Bank and Nano Banc. The forward test merges in the list's later closings,
  and says so.
- **Rules change.** The Tier 1 risk-based PCA lines moved in 2015 (Basel III), and CET1 didn't exist before then. It
  was reported as 0, not as missing. Flags apply the rule in force on each report date.
- **Zero isn't zero, either.** From 2020 about 37% of banks report 0 for every risk-based capital ratio. They
  elected the Community Bank Leverage Ratio framework, under which a qualifying bank above 9% leverage is deemed well
  capitalized and files no risk-based ratios. Read literally, those zeros produced thousands of false "undercapitalized"
  flags. A reported 0 is now treated as "not reported" (`score.reported_ratio`, tested).
- **Missing isn't zero.** About 0.25% of reports have no GAAP equity figure. Power BI treated it as zero capital, and
  its what-if count (1,317 banks) disagreed with SQL's (1,334) until both fell back to Tier 1 capital.

## Engineering

- **A downloader can "succeed" with garbage.** eCFR answers scripted requests with a "Request Access" page. The
  brokered-deposits rule sat in the guidance library as one junk passage until a gate checked passage counts and
  bot-page text. CFR sections now come from govinfo's official annual editions, which are also a fixed, citable
  version. (`src/guidance.py`)
- **Caches need the right key.** The guidance cache was keyed by source name, so a corrected URL still served the
  old file. It's keyed by URL now. Downloaded quarters are re-fetched automatically when new fields are added.
- **Leakage is the headline risk.** A random split scored AUC 0.993. The honest walk-forward model scored 0.88 when
  frozen at the end of 2007. Both stay in the results, so the difference is visible.
- **Least privilege has teeth.** The cloud load step failed because the pipeline identity couldn't see the full-text
  catalog. The fix wasn't more rights: schema changes now run at deploy time as the operator, and the pipeline only
  loads data.
- **Platform limits shape design:**
  - Power BI push datasets cap at 1M rows an hour, which slows every republish.
  - `kpi` is a reserved word in DAX.
  - Data Factory rejects `?` in activity names.
  - Full-text index DDL can't run inside a transaction.
  - Five-character pseudonyms collided, so they're seven characters now, with a uniqueness check.
- **Identity in Power BI is per user and per tenant.** The workspace was created by one sign-in, a guest account, and
  was invisible to the owner's member account in the same tenant. The pipeline identity needed a tenant setting,
  scoped to a security group, as well as workspace membership.

## AI agent

- **Check numbers against everything the model saw.** The model quoted "22%" from its own instructions, not from
  data. The checks now count the instructions and the question as sources, so a number the model invented still
  stands out.
- **Wording matters for rankings.** "Ranked 112th in California" was really a national rank, filtered to one state.
  The tool description now says the rank is national.
- **Users can forge history.** If the browser sends the conversation, it can put words in the analyst's mouth.
  History is server-side now, and a live test confirmed a planted "canary" turn was never seen.
  ([SECURITY.md](SECURITY.md))
- **Links are claims too.** The model may write a URL, so every URL is matched against tool results, and the page
  links only verified URLs on allowed hosts. A test with a planted malicious link checks this.
- **Refusals need rules, not hope.** An early version named a bank as "most likely to fail next year". A rule plus
  an eval case now cover the future, unmasking, and investment advice.
