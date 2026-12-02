# Scope: public enforcement actions as an early-warning signal

Status: **built 2026-12-02** (`src/enforcement.py`, results in [reports/ENFORCEMENT.md](../reports/ENFORCEMENT.md)).
Phase 0 outcome: FDIC and Federal Reserve sources were not downloadable (TLS failure / bot challenge), so coverage is
OCC + OTS. The universe is banks with charter class N, SB or SL (BankFind `DOCKET` is also filled for state banks).
OCC join rate 79% (target 95% not met: older actions' charters are missing from BankFind institutions). This file
is otherwise unchanged since it was written.

Prompted by United Fidelity Bank, fsb (closed 2026-11-27,
[reports/FORWARD_POST.md](../reports/FORWARD_POST.md)): the Call Report model ranked it #1 only in the last
report before the closing, while the OCC had put it under a public consent order in October 2023.

## Question

Does a bank being under a **public, formal enforcement action** add early warning beyond the Call Report
model, using only what was public at the time? And once a bank is under an order, can public data show
whether it is **resolving or deteriorating**?

## What was already looked at (disclosed, so the tests below are not blind)

An exploratory pass on 2026-11-30 (scratch, not committed) used OCC data only:

- 1,768 OCC institution actions (formal agreement, consent/C&D order, PCA directive, capital directive,
  safety-and-soundness order) matched to FDIC certs via the OCC charter number.
- OCC-chartered bank-quarters 2001–2023: under an order → 2.9% failed within a year vs 0.12% (10×);
  76 of 101 failed OCC banks were under an order in the year before failing.
- As a **model feature** it added nothing (walk-forward 2005–22 AUC 0.831 → 0.828, top-1% recall 0.33 → 0.34).
  As a **separate screen** ("model top 5% OR under order") it flagged 10.8% of bank-quarters and caught 77% of
  failing ones, vs 5.0% / 66% for the model alone.
- Order outcomes 2001–2021 (1,079 orders): 89% terminated (median 2.3 years), 11% ended in failure (median
  0.8 years). Escalated to a stronger order: 34% of banks failed vs 9%. PCA/capital directive: 80% failed.

Because these OCC numbers have been seen, the OCC results below are **confirmatory, not pre-registered**.
FDIC and Federal Reserve actions have **not** been looked at; predictions for them are written below before
any of that data is downloaded.

## Data

| Source | Covers | Access | Join to CERT | Status |
|---|---|---|---|---|
| OCC Enforcement Actions Search, `apps.occ.gov/EASearch/api/WebSearch/Actions?instOnly=true` | national banks, federal savings banks (post-7/2011 thrifts) | JSON, one call (2,658 institution actions) | `CharterNumber` = BankFind institutions `CHARTER` | works |
| OTS legacy order listing, `occ.gov/static/ots/enforcement/ots-enforcement-order-listing.xlsx` | thrifts before 7/2011 | xlsx | name + city + state (no cert) | to test |
| FDIC enforcement decisions and orders (orders.fdic.gov) | state non-member banks, state savings banks | web app; TLS chain failed from this machine | name + city + state, or cert if present | **spike needed** |
| Federal Reserve enforcement actions | state member banks, holding companies | web page behind a bot challenge | RSSD = institutions `FED_RSSD` | **spike needed** |

Phase 0 is a time-boxed spike (½ day) on FDIC and Fed access. If neither yields a clean, repeatable download,
the study stays **OCC + OTS only**, and every result is labeled with that coverage (about a fifth of bank-quarters,
roughly 100 of 564 failures since 2001).

Raw files go in `data/raw/enforcement/` (gitignored like the rest of `data/raw`). Fetch code in
`src/enforcement.py fetch`, URLs in `src/sources.py`, User-Agent = project name + contact address.

## Feature definitions (fixed before the tests)

All are computed **as of the report's availability date** (REPDTE + 45 days), using only actions already public:

- **public date** = issue date + 60 days (OCC releases monthly, about three weeks after month end).
  Sensitivity: 30 and 90 days.
- **under_order**: an action is public and not yet terminated. Termination counts from its own date + 60 days.
- **order_level**: the strongest open action: 1 = formal agreement, 2 = C&D / consent order / safety-and-soundness
  order, 3 = PCA directive or capital directive.
- **escalated_2y**: the bank moved to a higher level in the last two years.
- **years_under_order**: time since the first open action became public (capped at 10).
- **resolved_2y**: an order was terminated in the last two years (tests whether "recently cleared" is safer
  than "never under an order").
- Subject-matter flags (capital, asset quality, concentration, liquidity) are **out of scope** for v1. Too many
  features for about 100 OCC failures.

Included action types: formal agreement, C&D/consent order, PCA directive, capital directive, safety-and-soundness
order. Excluded: civil money penalties, restitution, securities, GLBA, and actions against individuals.
Compliance-only orders (BSA/AML, consumer) are kept in v1 and split out in a sensitivity check.

## How it is used (three options, tested in this order)

1. **Separate supervisory screen (expected to win).** The risk score keeps its two lenses (credit, rates and
   run). A third flag, "under a public order", sits beside the tier. It isn't blended in. Metric: recall and
   flag rate of "tier High+ OR under order" vs tier alone.
2. **Model feature.** Add the features to `train.logit(ALL_FEATURES)` in the same walk-forward. Kept only if
   walk-forward top-1% recall improves by at least 0.03 in both 2008–12 and 2013–22.
3. **Order progress tracker** (for banks under an order): the first-year trajectory (equity, NPL, Texas ratio,
   ROA) vs the resolved and failed reference paths; order status (open time vs the 2.3-year median,
   escalation); and capital-from-earnings vs capital added from outside while ROA < 0. Where an order's PDF
   sets numeric minimums, it also compares the Call Report against them.

## Evaluation

- Same machinery as the study: `split.walk_forward`, `WF_YEARS` 2005–2022, labels as-of, within-quarter ranks.
- Reported per regulator (OCC, OTS, FDIC, Fed), per era (2005–07, 2008–12, 2013–22), and pooled.
- **Forward check:** the frozen end-2023 setup on 2023Q4–2025Q3 reports (the pre-registered window), plus the
  post-cutoff addendum. United Fidelity is reported as the motivating case and **excluded** from any success count.
- Lead time: for failed banks, days from the first public order to failure vs from the first High+ tier.

## Predictions (written before FDIC/Fed data is downloaded)

1. FDIC- and Fed-supervised banks under an order fail within a year at **≥ 5×** the rate of the rest
   (OCC showed 10×; state banks with more small failures may dilute it).
2. As a model feature, enforcement status does **not** meet the keep rule (≥ 0.03 top-1% recall in both eras).
3. As a separate screen, "High+ OR under order" catches **≥ 8 points more** failing bank-quarters than High+ alone,
   while flagging **≤ 2×** as many bank-quarters.
4. Escalation to a PCA or capital directive precedes failure for **≥ 60%** of banks that receive one.
5. In 2008–12, the median failed bank's first public order comes **later** than its first High+ tier (the
   financial data moves first in a credit crisis). In 2013–22, the order comes first.

## Publication and naming rules (unchanged project rules apply)

- **Survivors are never named.** Banks under orders are publicly named by regulators, but this project
  publishes aggregates only, plus banks that failed.
- **Re-identification risk:** the dashboard shows pseudonymized banks. A public "under order" flag plus quarter,
  state and size could unmask a pseudonym by joining to the regulators' lists. So the flag does **not** go to
  SQL, Power BI or the chat for non-failed banks. At most, the dashboard gets aggregate counts per quarter.
- No scoring of open banks today. The tracker is shown only on historical (≤ 2023) or failed banks.
- Neutral framing: regulators are named as data sources, not judged. `tools/neutral_check.sh` before commit.

## Deliverables

- `src/enforcement.py fetch|build|run`: actions → as-of features → walk-forward + forward check.
- `reports/ENFORCEMENT.md` + `reports/enforcement.json` (aggregates + named failed banks).
- Tests: as-of correctness (no action used before its public date), no survivor rows in outputs, and the
  charter/RSSD join rate reported (target ≥ 95% of actions matched).
- One README paragraph and a blog section if results warrant it.

## Effort and cost

| Phase | Work | Estimate |
|---|---|---|
| 0 | FDIC / Fed access spike; OTS xlsx join | ½ day |
| 1 | fetch + as-of features + tests (OCC/OTS, then others if the spike works) | 1 day |
| 2 | walk-forward: feature vs screen; per regulator/era; sensitivity (lag, compliance-only) | ½ day |
| 3 | tracker reference paths + United Fidelity case + forward check | ½ day |
| 4 | write-up | ½ day |

Data is free. No LLM calls are needed (the OCC API already gives type, dates and subject matters). Azure:
none (research only, nothing goes to SQL/Power BI).

## Decisions needed from Willie

1. **Coverage:** do the FDIC/Fed spike (recommended), or stay OCC + OTS only.
2. **Dashboard:** keep enforcement research-only (recommended, because of the re-identification risk), or add
   aggregate counts per quarter.
3. **Timing:** the Azure trial ends 12/5. This work is local-only, so it doesn't depend on that date.
