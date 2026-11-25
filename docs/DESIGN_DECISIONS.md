# Design decisions

Each entry gives the choice, what was considered instead, and the cost we accepted. The project's aim is research a
supervisor, analyst or member of the public can check, so most choices favor **verifiable** over **clever**.

## Research design

**1. Historical scope, failed banks named, survivors pseudonymized.**
A ranking of open banks as "likely to fail" could feed the very runs the project studies; in 2023, uninsured
depositors left within hours. So:
- The data stops at 2023.
- Only banks that failed are named.
- Every other bank is a stable pseudonym from a keyed hash, with the key in Key Vault, never in code or SQL.
- Money amounts are rounded to 3 significant figures.

*Cost:* the project can't be a live monitoring tool. The one exception is the forward test (decision 7), which
follows strict publication rules. [SCOPE.md](SCOPE.md)

**2. As-of labels and walk-forward splits.**
- A report counts as public 45 days after its quarter ends.
- The label is "failed within the next 365 days".
- Training uses only outcomes whose window had closed before the test reports were public.
- A random split is kept as a deliberate leaky contrast. It scores AUC 0.993, against 0.88 when the same model is
  frozen at the end of 2007 and tested on the crisis.

*Cost:* fewer training rows early on. That's the honest price of not using the future.

**3. Simple, fixed models.**
- The models are logistic regression, gradient boosting for comparison, and three training-free rules.
- Settings were fixed in advance, and predictions were written down before the first run ([PLAN.md](PLAN.md)).
- The dashboard score uses the logistic model because its reasons (coefficient × standardized value) are
  explainable to a non-expert.

*Cost:* we leave some AUC on the table. Gradient boosting reached 0.96 vs 0.92 in the crisis.

**4. Two lenses instead of one model.**
- The risk score is the worse of two percentiles within the quarter: the credit model, and a "rates and run" lens
  (unrealized securities losses ÷ equity × uninsured share).
- No failures of the 2023 kind existed to train on. Its mechanism is written down as a rule, and labeled as
  hindsight.

*Cost:* in calm years, the rate lens flags many banks that don't fail. In the forward test it scored AUC 0.44 and
pulled the combined score below the credit lens alone.

**5. Calibration on the model's own out-of-sample record.**
- The 1-year failure probability is Platt-scaled on the model's earlier walk-forward predictions, using only
  outcomes known at the time.
- Of two declared variants, "last 3 years" was chosen on 2005–2012 alone.
- Scores outside the calibration range are clamped.

*Cost:* it lags regime changes. In the forward test it under-predicted by half and its curve was nearly flat. The
ranking held and the probability didn't. That's documented, not tuned away.

**6. Loss model with a "no estimate" zone.**
- The loss rate if a bank failed is a ridge regression on failed banks' last reports against the FDIC's published
  cost, chosen by leave-one-year-out on failures through 2010.
- Inputs are clamped to the training range.
- Banks larger than any failure the model has seen get **no estimate**, not an extrapolation.

*Cost:* there's no expected-cost figure for the largest banks, SVB included.

**7. A pre-registered forward test.**
- Reports from 2023 Q4 to 2025 Q3 were scored with the model frozen at the end of 2023.
- The predictions were committed before any new data was downloaded.
- Results are published as totals plus named failed banks only. Two of the five predictions failed, and that's
  reported as is. [FORWARD_TEST.md](FORWARD_TEST.md)

**8. PCA rules applied as they stood at the time.**
- The Tier 1 risk-based thresholds changed in 2015 (Basel III), and CET1 only exists from 2015.
- Each red flag is judged by the rule in force on its report date, and the threshold applied is stored with it.
- A single modern threshold would mislabel every 2008-era bank.

## Data and AI

**9. Azure SQL as the one serving store.**
- About 500k bank-quarters fit easily in the free SQL offer, so no Synapse, Databricks or Fabric warehouse is
  needed.
- Power BI and the agent read the same tables. A pipeline gate checks that SQL row counts equal the build's.

**10. Full-text search for guidance, not vectors.**
- SQL `FREETEXTTABLE` over 1,191 passages from 20 primary sources (statute, CFR, manuals, inspector-general
  reviews, research), with page numbers.
- No embedding cost or index to keep in sync.
- Quotes can be checked word for word against the stored passage.

*Cost:* weaker on paraphrased questions. The agent compensates by searching with the law's own terms.

**11. Fixed tools, never text-to-SQL.**
- The model picks one of 12 named, read-only queries and functions.
- Arguments are clamped and bound as parameters.
- The database identity can only `SELECT`.

*Cost:* questions outside the toolset get "the tools don't cover that". [SECURITY.md](SECURITY.md)

**12. Check every answer, and hand off the evidence.**
- Every quote, figure and URL in an answer must match a tool result. The page shows the result and makes only
  verified links clickable.
- Links are built server-side from stored keys: Power BI bank detail, and BankFind for failed banks.
- "Evidence (CSV/JSON)" downloads the exact rows behind the answer, so an analyst can take over.

**13. No web search.**
- Grounding with Bing was refused on the trial subscription, and was dropped anyway.
- Web pages are written after the fact (look-ahead) and aren't primary sources.
- The agent answers only from the study data and the guidance library.

**14. Server-side chat history.**
The client holds only an opaque id. Earlier turns are written by the server after real answers, so a user can't
forge what the analyst "said".

## Platform

**15. Data Factory for the flow, a container for the Python.**
- Data Factory gives ordering, polling, retries, timeouts, Fail activities and run history.
- The steps need a pinned Python environment and up to 20 minutes, which fits a Container Apps job. It's
  serverless, so it costs nothing between runs.
- Synapse and Databricks weren't needed at this size.

**16. Full rebuild, not incremental.**
Past quarters do change: amended Call Reports, revised FDIC cost estimates, and labels that turn positive when a
bank fails later. The models depend on all of history too. A full rebuild gives the same result for the same inputs,
and gates check complete outputs. Downloads are cached by quarter, which is the only incremental step.

**17. Quality gates that stop the run.**
- Every failure label must match the FDIC's published failed bank list (566 of 566).
- AUC floors, the scope rule and pseudonym checks are enforced.
- SQL counts must match the build.
- Guidance sources must be real documents, not bot pages.

A failed gate stops the run before SQL or Power BI change, and emails.

**18. Power BI push dataset and report as code.**
- The report is generated (`src/powerbi.py`, PBIR through the Fabric API). Pages, measures and the drill-down
  links are versioned with the code.
- A push dataset needs no gateway or refresh credentials.

*Cost:* there's a limit of 1M rows an hour, which slows republishing. An Import model on Azure SQL with
incremental refresh is the roadmap fix.

**19. Infrastructure as code with FinOps built in.**
- Bicep for every resource. YAML for every setting, name and tag; Bicep files hold none.
- Tags: `project`, `environment`, `owner`, `cost-center`, `managed-by`, `component`.
- A monthly budget filtered on the project tag, with alerts through the existing action group.
- `infra/down.sh` deletes only what carries this project's tag.

**20. Managed identities everywhere, least privilege.**
- No keys or connection strings.
- Each identity gets only what its job needs (see the table in [ARCHITECTURE.md](ARCHITECTURE.md)).
- Schema changes run as the operator at deploy time, so the pipeline identity only loads data.
