# bank-early-warning

Historical research: could public quarterly bank reports (FDIC Call Report data) have warned of bank
failures within a year, using only information available at the time? The project tests this on the
2008–2012 credit-driven failures and on the 2023 rate- and run-driven failures. It's a sibling of
../failed-bank-docai, covering the stage before a bank fails.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python src/fetch.py          # FDIC financials 2001Q1-2023Q4 + failures + FRED -> data/raw (skip if cached)
.venv/bin/python src/panel.py          # features + as-of labels -> data/processed/panel.parquet
.venv/bin/python src/train.py          # walk-forward + 2023 case + leaky contrast -> reports/RESULTS.md, results.json
.venv/bin/pytest -q tests
tools/neutral_check.sh                 # before every commit (term list in private/, untracked)
```

## Decisions / constraints

- **Scope ends 2023** (docs/SCOPE.md). Never score or publish anything after 2023 data. **Name failed banks
  only.** The panel has no names, and false positives are never named.
- Labels are as-of: report date + 45-day lag, then a 365-day window. Train only on rows whose window
  closed before the test rows were public (`src/split.py`). The random split is a leaky contrast only.
- Model settings are fixed in `src/train.py` and not tuned on test years. The predictions written before
  running are in docs/PLAN.md.
- Single sources of truth: `src/sources.py` (URLs, fields, scope dates, label constants) and
  `src/panel.py` (feature lists).
- Public framing is neutral: personal research, with agencies named only as data sources. Pass
  `tools/neutral_check.sh` before committing.
- Local git only, no remote yet. Ask before creating a GitHub repo. Azure is optional (docs/AZURE.md);
  follow the workspace spending rules.
- HTTP User-Agent = project name + contact@willieman.com.
