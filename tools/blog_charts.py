"""Static charts for the blog post, drawn from the committed reports (no raw data, failed banks only).

    .venv/bin/python tools/blog_charts.py <out_dir>

Reads reports/forward_post.json and reports/enforcement.json. The 2022 Q4 ranks for the two-lens chart are the
logit_credit and rule_rate_run columns of reports/RESULTS.md ("Report date 2022-12-31"), copied below.
Colors: blue/orange validated as a 2-slot categorical pair (orange is below 3:1 contrast, so every mark is
direct-labeled).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID, BAND = "#191919", "#666666", "#e6e6e6", "#f3f3f3"
DPI = 160

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 11, "text.color": INK, "axes.labelcolor": INK2,
    "axes.edgecolor": GRID, "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titlesize": 14, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "figure.facecolor": "white", "axes.facecolor": "white",
})

# reports/RESULTS.md, report date 2022-12-31, of 4,773 banks
RANKS_2022Q4 = {  # bank: (credit model rank, rates-and-run rule rank)
    "Silicon Valley Bank": (3746, 70),
    "Signature Bank": (2996, 269),
    "First Republic Bank": (3689, 630),
    "Citizens Bank (Sac City, IA)": (25, 239),
    "Heartland Tri-State Bank": (990, 503),
}
N_2022Q4 = 4773

LABELS = {
    "cost_of_funds": "Cost of funds", "unrealized_loss_assets": "Unrealized bond losses",
    "brokered_share": "Brokered deposits", "cre_to_capital": "Real estate ÷ capital", "roa": "Return on assets",
    "loans_to_assets": "Loans ÷ assets", "equity_ratio": "Equity ratio", "leverage_ratio": "Leverage ratio",
    "npl_ratio": "Bad loans (noncurrent)", "texas_ratio": "Texas ratio", "nim": "Net interest margin",
    "htm_adjusted_equity": "Capital after bond losses", "cre_share": "Real estate share of loans",
}


def _save(fig, out: Path, name: str) -> None:
    fig.savefig(out / name, dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(out / name)


def two_lenses(out: Path) -> None:
    banks = list(RANKS_2022Q4)[::-1]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.axvspan(95, 100, color=BAND, zorder=0)
    ax.text(97.5, len(banks) - 0.35, "riskiest\n5%", ha="center", va="bottom", fontsize=9, color=INK2)
    for i, b in enumerate(banks):
        c, r = (100 * (1 - k / N_2022Q4) for k in RANKS_2022Q4[b])
        ax.plot([c, r], [i, i], color=GRID, lw=2, zorder=1)
        ax.scatter([c], [i], s=90, color=BLUE, zorder=3, edgecolor="white", linewidth=2)
        ax.scatter([r], [i], s=90, color=ORANGE, zorder=3, edgecolor="white", linewidth=2)
        ax.text(c, i + 0.22, f"#{RANKS_2022Q4[b][0]:,}", ha="center", fontsize=9, color=INK2)
        ax.text(r, i - 0.24, f"#{RANKS_2022Q4[b][1]:,}", ha="center", va="top", fontsize=9, color=INK2)
    ax.set_yticks(range(len(banks)), banks)
    ax.set_xlim(0, 100)
    ax.set_ylim(-0.6, len(banks) - 0.1)
    ax.set_xlabel("Riskier than this % of banks (2022 Q4 report, 4,773 banks; labels = rank)")
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.tick_params(axis="y", length=0)
    ax.scatter([], [], color=BLUE, s=60, label="Credit model (2008 playbook)")
    ax.scatter([], [], color=ORANGE, s=60, label="Rates-and-run rule (hindsight)")
    ax.legend(loc="lower left", frameon=False, fontsize=10, bbox_to_anchor=(0, 1.0), ncol=2)
    ax.set_title("Two lenses on the 2023 failures", pad=30)
    _save(fig, out, "two_lenses_2022q4.png")


def ufb_timeline(out: Path) -> None:
    fp = json.loads((REPORTS / "forward_post.json").read_text())["banks"][0]
    s = pd.DataFrame(fp["reports"])
    s["report"] = pd.to_datetime(s["report"])
    tr = pd.DataFrame(json.loads((REPORTS / "enforcement.json").read_text())["united_fidelity"]["rows"])
    tr["report"] = pd.to_datetime(tr["report"])
    tr = tr[tr["report"] >= s["report"].min()]

    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 6.2), sharex=True, height_ratios=[3, 2])
    for lo, hi, name, shade in [(80, 95, "Elevated\n(top 20%)", BAND), (95, 101, "High or\nCritical\n(top 5%)", "#e4e4e4")]:
        a1.axhspan(lo, hi, color=shade, zorder=0)
        a1.text(1.01, (lo + min(hi, 100)) / 2, name, transform=a1.get_yaxis_transform(), ha="left", va="center",
                fontsize=9, color=INK2)
    a1.plot(s["report"], s["risk_score"], color=BLUE, lw=2, marker="o", ms=6, mec="white", mew=1.5, zorder=3)
    last = s.iloc[-1]
    a1.annotate(f"#{last['rank']} of {last['of']:,}", (last["report"], last["risk_score"]), xytext=(-12, -4),
                textcoords="offset points", ha="right", va="top", fontsize=10, fontweight="bold")
    best = s.iloc[:-1]["risk_score"].max()
    a1.annotate(f"best before that: {best:.0f}th percentile", (s.iloc[:-1].loc[s.iloc[:-1]['risk_score'].idxmax(), 'report'], best),
                xytext=(0, 10), textcoords="offset points", ha="center", fontsize=9, color=INK2)
    a1.set_ylim(50, 101)
    a1.set_ylabel("Risk score (percentile)")
    a1.grid(axis="y", color=GRID, lw=0.8)
    a1.set_title("United Fidelity Bank: normal on paper until the last report", pad=12)

    a2.bar(tr["report"], tr["nonaccrual_pct_loans"], width=60, color=ORANGE, zorder=3)
    for _, r in tr.iloc[[0, -2, -1]].iterrows():
        a2.text(r["report"], r["nonaccrual_pct_loans"] + 2, f"{r['nonaccrual_pct_loans']:.1f}%", ha="center",
                fontsize=9, color=INK2)
    a2.set_ylabel("Nonaccrual loans\n(% of loans)")
    a2.set_ylim(0, 85)
    a2.grid(axis="y", color=GRID, lw=0.8)
    order_public = pd.Timestamp("2023-12-30")
    closed = pd.Timestamp(fp["failed"])
    for ax in (a1, a2):
        ax.axvline(order_public, color=INK2, lw=1, ls=(0, (3, 3)))
        ax.axvline(closed, color=INK, lw=1)
    a2.text(order_public + pd.Timedelta(days=15), 80, "OCC consent order\npublic (Dec 2023)", fontsize=9, color=INK2, va="top")
    a1.text(closed - pd.Timedelta(days=15), 56, "closed\nNov 27, 2026", fontsize=9, color=INK, va="bottom", ha="right")
    a2.set_xlabel("Report date (each report is public about 45 days later)")
    fig.align_ylabels()
    _save(fig, out, "ufb_timeline.png")


def ufb_contributions(out: Path, report: str = "2025-09-30") -> None:
    fp = json.loads((REPORTS / "forward_post.json").read_text())["banks"][0]
    row = next(x for x in fp["reports"] if x["report"] == report)
    c = pd.Series(row["logodds_vs_median_by_feature"])
    c = c[c.abs() >= 0.25].sort_values()
    c = pd.concat([c, pd.Series({k: c_ for k, c_ in pd.Series(row["logodds_vs_median_by_feature"])[["npl_ratio", "texas_ratio"]].items()})])
    c = c[~c.index.duplicated()].sort_values()
    fig, ax = plt.subplots(figsize=(9, 5.2))
    colors = [ORANGE if v > 0 else BLUE for v in c.values]
    ax.barh([LABELS.get(k, k) for k in c.index], c.values, color=colors, height=0.62, zorder=3)
    for i, v in enumerate(c.values):
        ax.text(v + (0.05 if v >= 0 else -0.05), i, (f"{v:+.1f}" if abs(v) >= 0.05 else "0.0"), va="center", ha="left" if v >= 0 else "right",
                fontsize=9, color=INK2)
    ax.axvline(0, color=INK2, lw=1)
    up, down = c[c > 0].sum(), c[c < 0].sum()
    ax.set_xlabel("Push on the model's log-odds vs the median bank (positive = riskier)")
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(min(c.min(), 0) - 0.6, max(c.max(), 0) + 0.6)
    ax.set_title(f"What moved the score, {pd.Timestamp(report):%Y} Q{pd.Timestamp(report).quarter} report", pad=28)
    ax.text(0, 1.02, f"Riskier: +{up:.1f}   Safer: {down:.1f}   Bad loans and Texas ratio: about 0",
            transform=ax.transAxes, fontsize=10, color=INK2)
    _save(fig, out, "ufb_contributions.png")


def orders(out: Path) -> None:
    lv = json.loads((REPORTS / "enforcement.json").read_text())["univariate"]["by_level"]
    names = {"no open order": "No open order", "formal/supervisory agreement": "Formal agreement",
             "cease-and-desist / consent order": "Cease-and-desist /\nconsent order",
             "PCA or capital directive": "PCA or capital\ndirective"}
    x = [names[k] for k in lv]
    y = [100 * v["fail_rate"] for v in lv.values()]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.bar(x, y, color=BLUE, width=0.55, zorder=3)
    for i, (v, k) in enumerate(zip(y, lv.values())):
        ax.text(i, v + 0.5, f"{v:.1f}%" if v >= 1 else f"{v:.2f}%", ha="center", fontsize=11, fontweight="bold")
        ax.text(i, -2.6, f"{k['bank_quarters']:,} bank-quarters", ha="center", fontsize=8.5, color=INK2)
    ax.set_ylim(-3.5, 24)
    ax.set_yticks([0, 5, 10, 15, 20], ["0%", "5%", "10%", "15%", "20%"])
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="x", length=0, pad=18)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_ylabel("Failed within a year")
    ax.set_title("Stronger public orders, higher failure rates (OCC + OTS banks, 2001–2023)", pad=12)
    _save(fig, out, "orders_fail_rate.png")


def remediation_paths(out: Path) -> None:
    r = json.loads((REPORTS / "remediation.json").read_text())["did_it_happen"]
    steps = {"Raise capital (Tier 1 dollars up 5%+)": "Raised capital",
             "Return to profit (ROA > 0 a year later)": "Back to profit\n(if losing money)",
             "Replace brokered deposits (share down 25%+)": "Replaced brokered\ndeposits (if heavy)",
             "Cut construction loans (dollars down 25%+)": "Cut construction\nloans (if heavy)",
             "Shrink the balance sheet (assets down 5%+)": "Shrank assets"}
    groups = [("Failed", ORANGE, "Failed"), ("Merged or closed without failing", BLUE, "Merged / closed, not failed"),
              ("Still open at end-2022", AQUA, "Still open at end-2022")]
    fig, ax = plt.subplots(figsize=(9, 5.2))
    h = 0.26
    names = list(steps)[::-1]
    for j, (g, col, lab) in enumerate(groups):
        ys = [i + (1 - j) * h for i in range(len(names))]
        vals = [100 * r[n][g]["took"] for n in names]
        ax.barh(ys, vals, height=h - 0.03, color=col, label=lab, zorder=3)
        for y, v in zip(ys, vals):
            ax.text(v + 0.8, y, f"{v:.0f}%", va="center", fontsize=8.5, color=INK2)
    ax.set_yticks(range(len(names)), [steps[n] for n in names])
    ax.set_xlim(0, 75)
    ax.set_xlabel("Share of banks that did it within a year of entering the Critical tier")
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.tick_params(axis="y", length=0)
    hd, lb = ax.get_legend_handles_labels()
    ax.legend(hd, lb, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3, frameon=False, fontsize=10)
    ax.set_title("What 1,699 Critical-tier banks did next, by how they ended (2005–2021)", pad=30)
    _save(fig, out, "remediation_paths.png")


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs" / "images")
    out.mkdir(parents=True, exist_ok=True)
    two_lenses(out)
    ufb_timeline(out)
    ufb_contributions(out)
    orders(out)
    remediation_paths(out)
