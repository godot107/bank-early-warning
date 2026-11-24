# Prior art

This is academic and supervisory literature, not Kaggle. The consensus result is that bank failures are
predictable from fundamentals. This project re-tests that claim on public data with strict as-of discipline,
and then asks whether it still held in 2023.

| Work | What it found | What we take |
|---|---|---|
| Correia, Luck & Verner, *Failing Banks* (NBER w32907, 2024; QJE) | Failures 1865–2023 are highly predictable from fundamentals: rising non-performing loans, weakening solvency, and costly non-core funding years ahead. AUC is about 90–95% after deposit insurance, and pseudo-out-of-sample is nearly as good as in-sample. | Main benchmark: a solvency + asset-quality + funding model should reach AUC around 0.9 out of time. Our feature groups mirror theirs. |
| Cole & White, *Déjà Vu All Over Again* (J. Financial Services Research 42(1), 2012) | CAMELS proxies plus commercial real estate and construction exposure explain the 2009 failures, just as they did in the previous crisis. | CRE and construction concentration features. A logistic model as the interpretable baseline. |
| Jiang, Matvos, Piskorski & Seru, *Monetary Tightening and U.S. Bank Fragility in 2023* (NBER w31048; JFE 2024) | Rate hikes cut the market value of bank assets, and the losses were mostly unhedged. Combined with high uninsured deposits, many banks were open to self-fulfilling runs. SVB was in the extreme tail on uninsured leverage. | The rate/liquidity module: unrealized securities losses, HTM-adjusted equity and uninsured share/coverage, plus a training-free `rule_rate_run` written down before looking at 2023 scores. |
| FDIC/Fed off-site models (e.g. SCOR, SEER) | Supervisors have run Call-Report early-warning models for decades. | Confirms the framing: this re-creates a known class of tool on public data and does not claim novelty in the method. |

## Our angle (what the literature mostly doesn't show a general reader)

1. **Strict as-of honesty.** A 45-day reporting lag, training only on outcomes resolved before each
   prediction date, and a walk-forward test year by year. The leaky random split is shown next to it so
   readers can see how much inflation leakage buys.
2. **Regime shift as the headline.** A model trained on the 2008-era (credit) failures is tested on the
   2023 (rate + run) failures. Expectation, recorded before running: it ranks the 2023 runs poorly, because
   nothing like them is in its training data. The rate-run rule should do better on 2023 and worse on 2008.
3. **Watch-list metrics.** We report recall in the riskiest 1% each quarter and lead time in months. AUC
   alone is not enough: with roughly 0.5% positives, a good AUC can still mean a useless watch list.
4. **Plain language plus reproducibility.** Free data, one command per step, and an executed notebook.

Citations were checked against NBER, RePEc and Springer records on 2026-11-24. Quote figures only from
the published versions.

- https://www.nber.org/papers/w32907
- https://doi.org/10.1007/S10693-011-0116-9
- https://www.nber.org/papers/w31048
