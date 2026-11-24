"""Build + execute notebooks/eda.ipynb (imports src/, no duplicated logic). Figures -> reports/figures/.

    .venv/bin/python tools/build_notebook.py
"""
from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

ROOT = Path(__file__).resolve().parents[1]
NB = ROOT / "notebooks" / "eda.ipynb"

cells = [
    ("md", """# Bank failures, 2001–2023: what the public reports showed beforehand

This notebook explores the data before any model sees it. One row is one bank's quarterly report (FDIC Call
Report data). The label asks whether the bank failed within a year after that report became public.
Only banks that failed are named (see `docs/SCOPE.md`)."""),
    ("code", """import sys; sys.path.insert(0, '../src')
import numpy as np, pandas as pd, matplotlib.pyplot as plt
from sources import FIGURES, RAW
from panel import failures_table, ALL_FEATURES
FIGURES.mkdir(parents=True, exist_ok=True)
panel = pd.read_parquet('../data/processed/panel.parquet')
fails = failures_table()
fails = fails[fails.FAILDATE.dt.year >= 2001]
print(f"{len(panel):,} bank-quarters, {panel.CERT.nunique():,} banks, {len(fails)} failures 2001-2023")"""),
    ("md", "## 1. Two waves, two different causes\nFailures per year, with the policy rate for context."),
    ("code", """ff = pd.read_csv(RAW / 'fred' / 'FEDFUNDS.csv', parse_dates=[0]); ff.columns = ['date', 'fedfunds']
fy = fails.groupby(fails.FAILDATE.dt.year).size().reindex(range(2001, 2024), fill_value=0)
fig, ax = plt.subplots(figsize=(10, 4))
ax.bar(fy.index, fy.values, color='#4a6fa5'); ax.set_ylabel('bank failures')
ax2 = ax.twinx(); m = ff.date.dt.year.between(2001, 2023)
ax2.plot(ff.date.dt.year[m] + ff.date.dt.month[m] / 12, ff.fedfunds[m], color='#c0504d'); ax2.set_ylabel('fed funds %')
ax.set_title('U.S. bank failures per year vs the federal funds rate'); fig.tight_layout()
fig.savefig(FIGURES / 'failures_per_year.png', dpi=130); fy.to_frame('failures').T"""),
    ("md", """## 2. Event time: how ratios moved in the quarters before failure
Each failed bank's reports are aligned to its failure date (quarter 0 = last report before failing). The
median failed bank is compared with the median of all banks in the same quarters."""),
    ("code", """f = panel.dropna(subset=['FAILDATE']).copy()
f['qtr_before'] = -((f.FAILDATE - f.REPDTE).dt.days // 91)
f = f[f.qtr_before >= -16]
f['era'] = np.where(f.FAILDATE.dt.year <= 2014, '2008-2014 wave', '2015-2023')
cols = ['npl_ratio', 'equity_ratio', 'roa', 'brokered_share', 'unrealized_loss_equity', 'uninsured_share']
allmed = panel.groupby('REPDTE')[cols].median().median()
fig, axes = plt.subplots(2, 3, figsize=(13, 7))
for ax, c in zip(axes.flat, cols):
    for era, g in f.groupby('era'):
        ax.plot(g.groupby('qtr_before')[c].median(), label=era)
    ax.axhline(allmed[c], color='grey', ls='--', lw=1, label='all banks (median)'); ax.set_title(c)
axes[0, 0].legend(fontsize=8); fig.suptitle('Median failed bank, quarters before failure'); fig.tight_layout()
fig.savefig(FIGURES / 'event_time.png', dpi=130)"""),
    ("md", """## 3. 2022: the hidden securities losses
Unrealized losses on securities relative to equity, at 2022Q4, for every bank. The banks that failed in
2023 are marked. Held-to-maturity losses don't appear in GAAP equity or in most banks' regulatory capital."""),
    ("code", """q = panel[panel.REPDTE == '2022-12-31'].copy()
q = q.merge(fails[['CERT', 'NAME']], on='CERT', how='left')
fig, ax = plt.subplots(figsize=(10, 4.5))
ax.scatter(q.uninsured_share, q.unrealized_loss_equity.clip(upper=3), s=4, alpha=.3, color='grey', label='all banks')
fq = q[q.NAME.notna() & (q.FAILDATE > '2023-01-01')]
ax.scatter(fq.uninsured_share, fq.unrealized_loss_equity.clip(upper=3), s=40, color='#c0504d', label='failed in 2023')
for _, r in fq.iterrows():
    ax.annotate(r.NAME.title(), (r.uninsured_share, min(r.unrealized_loss_equity, 3)), fontsize=8, xytext=(4, 2), textcoords='offset points')
ax.set_xlabel('uninsured deposits / deposits'); ax.set_ylabel('unrealized securities losses / equity (capped at 3)')
ax.set_title('2022Q4: hidden losses vs runnable deposits'); ax.legend(); fig.tight_layout()
fig.savefig(FIGURES / 'rate_run_2022q4.png', dpi=130)
fq[['NAME', 'FAILDATE', 'equity_ratio', 'leverage_ratio', 'htm_adjusted_equity', 'unrealized_loss_equity', 'uninsured_share', 'npl_ratio']].round(3)"""),
    ("md", "## 4. Feature coverage\nShare of rows with each feature present (models impute or handle missing values)."),
    ("code", "panel[ALL_FEATURES].notna().mean().round(3).sort_values().to_frame('coverage').T"),
]

nb = nbf.v4.new_notebook()
nb.cells = [nbf.v4.new_markdown_cell(s) if k == "md" else nbf.v4.new_code_cell(s) for k, s in cells]
ExecutePreprocessor(timeout=600, kernel_name="python3").preprocess(nb, {"metadata": {"path": str(NB.parent)}})
NB.parent.mkdir(exist_ok=True)
nbf.write(nb, NB)
print("wrote", NB)
