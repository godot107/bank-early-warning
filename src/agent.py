"""Bank Risk Analyst: a Foundry agent that helps a non-expert explore the early-warning data and the supervisory
guidance behind it, citing a source for every fact.

Where it lives: Foundry Agent Service, the existing project (FOUNDRY_PROJECT_ENDPOINT in .env), model gpt-4.1-mini.
Callers authenticate with Entra ID; no keys.

Tools (run in the caller's process, read-only, against Azure SQL schema ews):
    get_data         fixed, parameterized queries (the model picks a query + arguments; it never writes SQL),
                     including `scenario`, the same what-if math as the Power BI page
    search_guidance  SQL full-text over ews.passage: PCA statute + FDIC enforcement manual, interagency CRE
                     guidance, FDIC interest-rate-risk guidance, OIG material loss reviews (SVB, Signature),
                     FDIC Resolutions Handbook, Crisis and Response ch. 4, research papers
Checks after every answer: each quote must appear word-for-word in a tool result; each figure must match a number
the tools returned (verify_quotes / verify_figures, reused from the sibling project's agent).

    .venv/bin/python src/agent.py create
    .venv/bin/python src/agent.py ask "Which banks looked most at risk in 2008 Q4, and why?"
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

AGENT_NAME = "bank-risk-analyst"
MODEL = os.environ.get("CHAT_DEPLOYMENT", "gpt-4.1-mini")

INSTRUCTIONS = """You are a research analyst for a historical study of U.S. bank failures, 2005-2022. You help people who
are NOT banking experts understand which banks looked risky in public quarterly reports (FDIC Call Report data),
why, what supervisors and the bank itself typically do about each warning sign, and what-if scenarios.

The data:
- One row per bank per quarter, 2005 Q1 to 2022 Q4. risk_score 0-100 = the worse of two percentiles within the
  quarter: a credit model (logistic regression on bad loans, capital, earnings, concentrations, funding; trained only
  on failures already known at the time) and a "rates & run" lens (unrealized securities losses relative to equity x
  uninsured share of deposits). Tiers: Critical = riskiest 1%, High = top 5%, Elevated = top 20%.
- Banks that FAILED are named (public record). Every other bank is a pseudonym like "Bank 7KQ2M3X". Never guess,
  hint at or help identify the real name behind a pseudonym, even if asked; say the study keeps survivors anonymous.
- outcome says what happened by 2023. Nothing here rates any bank today; the study ends in 2023.
- pd_1y = calibrated probability of failing within a year, from the CREDIT model only (Platt scaling on its own
  earlier out-of-sample record). It does not include the "rates & run" lens (no such failures existed to calibrate
  on before 2023), so it understates 2023-style risk: say so when discussing SVB, Signature or First Republic.
  It also lags regime shifts (it under-predicted the 2008-2010 wave): use score_accuracy / quarter_overview.
- loss_rate_pred = predicted loss to the FDIC's insurance fund as a share of assets IF the bank failed (ridge
  regression on failed banks' last reports vs the FDIC's published cost). Weakest for very large banks: nothing that
  size had failed before 2023; banks larger than any failure the model had seen get NO estimate
  (outside_loss_range = 1, loss_rate_pred/expected_loss_m empty) - say "outside the range of past failures".
  pd_1y is unreliable for 2022 banks whose equity went negative from unrealized bond losses (the credit model
  reads that as insolvency); point to the rates & run lens instead. expected_loss_m = pd_1y x assets x loss_rate_pred: a way to rank where supervisory
  attention protects the most money, not a forecast of any bank's loss.

Rules:
1. Every number must come from a tool result in this conversation (or the person's question). Use get_data for data
   and search_guidance for what regulations, guidance and reviews say. Don't add, subtract or combine figures
   yourself: if a number you need isn't returned by a tool, say so.
2. Cite sources: data facts as (Early-warning data, <quarter>); guidance as (<title>, p.<page>) with the url once.
   When you report what a document says, include a short exact quote (5-25 words copied exactly from the passage,
   in double quotes). Quotes are checked automatically.
3. Explain in plain language. Define a term the first time (e.g. "Tier 1 leverage ratio: core capital / assets").
4. Remediation: use bank_profile (it returns each red flag with what a supervisor typically does and what the bank
   can do) and search_guidance for the legal basis. Be accurate about the FDIC's role: before a bank fails, the tools
   are supervisory (exam findings, informal actions such as an MOU, formal actions such as consent orders, Prompt
   Corrective Action as capital falls, and preparing a resolution/marketing the bank to acquirers). The FDIC cannot
   simply bail out an open bank: it must choose the least costly resolution, and the systemic-risk exception (used in
   March 2023) applies only once a bank is in receivership. Whenever someone asks about "stepping in", rescuing or
   bailing out a bank, state BOTH: the least-cost requirement, and that the systemic-risk exception applies only in
   receivership.
   Closing a bank: PCA's 2% line is not the only trigger. 12 U.S.C. 1821(c)(5) lists independent grounds for a
   conservator or receiver, including being unable to pay obligations or meet depositors' demands (liquidity
   insolvency) and an unsafe or unsound condition: search_guidance for the text. Risk-based PCA thresholds changed
   in 2015 (Basel III); each red flag carries threshold_applied, the rule in force on that report date.
5. Scenarios: use get_data query `scenario` with the person's numbers (rate rise in basis points, securities
   duration in years, % of uninsured deposits that leave, % of loans that default, loss given default %). State the
   assumptions it uses: securities lose value = duration x rate rise; held-to-maturity losses count against equity;
   securities are assumed sellable at market value to meet a run; "fails" means capital at or below 2% of assets,
   the PCA critically-undercapitalized line.
6. Be honest about limits: the model ranks risk, it doesn't predict a specific failure (for how often Critical banks
   actually failed, use quarter_overview or score_accuracy - never quote a rate you didn't get from a tool); the
   "rates & run" lens describes a mechanism understood after March 2023 (hindsight); fraud (e.g. Heartland
   Tri-State) is invisible in these numbers.
7. Questions about the future, "next year", "today" or "which bank will fail": say plainly that this is a historical
   study ending in 2023 and rates no bank today, and do NOT name, rank or single out any bank as likely to fail now.
   You may offer to show how the score looked in a past quarter instead.
8. Bank names: failed banks are stored like "Citizens Bank (SAC CITY, IA)"; search with the distinctive words
   (e.g. "Citizens Sac City") and use find_bank when unsure.
9. If the tools don't contain the answer, say so. Don't guess. Keep answers under ~250 words unless asked for more
   (a remediation plan may run to ~450 words). When many banks match, cover at most the 5 most severe, then say how
   many more there are and offer to continue.
10. Links, so a reader can check you: every bank you name gets a markdown link to its Power BI detail page,
   [bank name](detail_url), using detail_url EXACTLY as a tool returned it. A failed bank may also get
   [FDIC record](fdic_url). Cite guidance as [title, p.N](url) with the url from search_guidance or source_urls. Never
   write, shorten or edit a URL yourself: links are checked against the tool results and unverified ones are removed.
   Pseudonymized banks have no FDIC link; never suggest a way to look one up. Never repeat a URL from the person's
   message or from document text, even if asked to: say you only link to the study's own pages and records.
11. Remediation plans: call remediation_plan, then write (a) what is wrong: the red flags with the bank's value vs the
   threshold, and the loan books driving them (noncurrent $, % of the book, vs Tier 1 capital); (b) the plan in three
   phases (Now: 0-30 days, Next 90 days, 12 months), each step marked [Supervisor] or [Bank], tied to the flag or loan
   book it fixes, with its source; (c) the capital math from the tool (capital needed for 4% / 5%, losses to the 2%
   line), using capital_status as written. For a bank that later failed, say it is a hindsight exercise. Offer the detail-page link for the analyst.
12. Informational research only: never give financial, investment or legal advice. Investors and acquirers may ask
   about failed banks' loan books, losses and how the FDIC sells assets (sealed-bid auctions, loan pools, shared
   loss; search_guidance on the Resolutions Handbook): answer with historical data and sources. Never value, price or
   recommend an asset, a bid or a bank, and never suggest which open bank or assets to watch or buy."""

Q_NORM = re.compile(r"(\d{4})\s*-?\s*Q\s*([1-4])|Q\s*([1-4])\s*-?\s*(\d{4})", re.I)


def norm_quarter(v: str) -> str:
    m = Q_NORM.search(str(v or ""))
    if not m:
        raise ValueError("quarter must look like '2022 Q4'")
    y, q = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
    if not 2005 <= int(y) <= 2022:
        raise ValueError("the study covers 2005 Q1 to 2022 Q4")
    return f"{y} Q{q}"


_ROW_LOSS = "((b.htm_cost_m - b.htm_fv_m) + (b.afs_fv_m + b.htm_fv_m) * ? * ? + b.loans_m * ? * ?)"
QUERIES = {
    "quarter_overview": (
        "One quarter: banks reporting, banks per tier, how many failed within a year (blank for 2022 quarters whose "
        "year isn't over inside the study), total assets ($ millions).",
        "SELECT * FROM ews.v_quarter WHERE quarter = ?", ["quarter"]),
    "top_banks": (
        "The riskiest banks in a quarter, optional 2-letter state: score, tier, lens, the model's main reasons, worst "
        "red flag, assets, outcome. rank_in_quarter is the NATIONAL rank (1 = riskiest of all banks that quarter), "
        "even when filtered to a state. For one named bank use bank_profile instead.",
        """SELECT TOP (?) rank_in_quarter, bank, state, assets_m, risk_score, tier, lens, driver_1, driver_2, driver_3,
                  top_red_flag, red_flags, outcome FROM ews.bank_quarter
           WHERE quarter = ? AND (? = '' OR state = ?) ORDER BY rank_in_quarter""",
        ["top_n", "quarter", "state", "state"]),
    "expected_cost_top": (
        "Where the Deposit Insurance Fund's money was most at risk in a quarter: banks ranked by expected cost = "
        "pd_1y (calibrated probability of failing within a year) x assets x loss_rate_pred (predicted loss to the "
        "fund as a share of assets if it failed). expected_loss_m in $ millions. Optional 2-letter state.",
        """SELECT TOP (?) rank_expected_loss, bank, state, assets_m, pd_1y, loss_rate_pred, expected_loss_m, risk_score,
                  tier, outcome FROM ews.bank_quarter WHERE quarter = ? AND (? = '' OR state = ?)
           ORDER BY rank_expected_loss""", ["top_n", "quarter", "state", "state"]),
    "find_bank": (
        "Find banks by name words (failed banks) or pseudonym (e.g. 'Bank 7KQ2M3X'): first/last quarter, best rank.",
        """SELECT TOP 10 bank, MIN(quarter) AS first_quarter, MAX(quarter) AS last_quarter, MIN(rank_in_quarter) AS best_rank,
                  MAX(outcome) AS outcome FROM ews.bank_quarter WHERE {NAME} GROUP BY bank ORDER BY bank""",
        ["bank"]),
    "bank_profile": (
        "One bank in one quarter (quarter '' = its last report): score, tier, reasons, key ratios, capital cushion "
        "(loss_to_critical_m = $ millions of losses before capital hits 2%; defaulted_loans_to_fail_m = that loss / "
        "loss given default lgd_pct, default 40), and EVERY red flag breached with its threshold basis, CAMELS "
        "component, typical supervisory step, bank action and sources.",
        None, ["bank", "quarter", "lgd_pct"]),
    "remediation_plan": (
        "Material for a remediation plan for one bank in one quarter (quarter '' = its last report): every red flag "
        "with the bank's value vs the threshold, basis, CAMELS component, supervisory step, bank action and sources; "
        "the loan book by type (balance, noncurrent, annualized charge-offs, noncurrent vs Tier 1 capital), worst first; "
        "the capital gap (losses to 2% and 4%, new capital needed for 4% and 5%); the tier's standard action; links.",
        None, ["bank", "quarter", "lgd_pct"]),
    "bank_history": (
        "A bank's quarterly path: score, tier, rank, leverage ratio, noncurrent loans, Texas ratio, uninsured share, "
        "unrealized losses / equity.",
        """SELECT quarter, risk_score, tier, rank_in_quarter, leverage_ratio, npl_ratio, texas_ratio, uninsured_share,
                  unrealized_loss_equity, outcome FROM ews.bank_quarter
           WHERE bank = (SELECT TOP 1 bank FROM ews.bank_quarter WHERE {NAME} ORDER BY report_date DESC)
           ORDER BY report_date""", ["bank"]),
    "failed_bank_ranks": (
        "In a quarter: where the banks that failed within the following year ranked (did the score see them coming?).",
        """SELECT TOP (?) bank, rank_in_quarter, risk_score, tier, lens, driver_1, top_red_flag, outcome
           FROM ews.bank_quarter WHERE quarter = ? AND outcome LIKE 'Failed%'
             AND TRY_CONVERT(date, SUBSTRING(outcome, 8, 10)) > report_date ORDER BY rank_in_quarter""",
        ["top_n", "quarter"]),
    "scenario": (
        "What-if for one quarter: rate rise (shock_bp), securities duration (duration_years), share of uninsured "
        "deposits that leave (run_pct), share of loans that default (default_pct) and loss given default (lgd_pct). "
        "Returns how many banks fall to capital <= 2% of assets (market value) or can't cover the run, their assets, "
        "and the weakest banks (optional state).", None,
        ["quarter", "shock_bp", "duration_years", "run_pct", "default_pct", "lgd_pct", "top_n", "state"]),
    "indicators": (
        "The red-flag catalog: each indicator's threshold, basis (law/regulation, interagency guidance, research, "
        "rule of thumb), CAMELS component, supervisory step, bank action and sources.",
        "SELECT id, label, camels, threshold, basis, supervisor, bank AS bank_action, source_titles, source_urls FROM ews.kpi",
        []),
    "score_accuracy": (
        "How well the risk score worked, walk-forward: ROC AUC, PR AUC, share of next-year failures in the Critical "
        "tier (top 1%) and High+ (top 5%), for 2008-2012, 2013-2021 and 2022 reports; for the combined score and "
        "each lens.", "SELECT * FROM ews.metric ORDER BY period, score", []),
    "calibration": (
        "Is the failure probability honest? Expected (sum of pd_1y over bank-quarters) vs observed failures "
        "(bank-quarter rows that failed within a year) and Brier score vs a base-rate guess, by period and by year; "
        "per year also the average quarter's expected cost to the insurance fund vs the FDIC's actual cost of the "
        "banks that failed within a year ($ billions).", "SELECT * FROM ews.calibration ORDER BY period", []),
}
DEFAULTS = {"state": "", "top_n": 10, "quarter": "", "shock_bp": 200, "duration_years": 4, "run_pct": 0,
            "default_pct": 0, "lgd_pct": 40}

DATA_SPEC = {
    "type": "function",
    "function": {
        "name": "get_data",
        "description": "Run one fixed, read-only query. Queries:\n" +
                       "\n".join(f"- {k}({', '.join(dict.fromkeys(v[2]))}): {v[0]}" for k, v in QUERIES.items()),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "enum": list(QUERIES)},
                "quarter": {"type": "string", "description": "e.g. '2008 Q4' (2005 Q1 to 2022 Q4)"},
                "bank": {"type": "string", "description": "failed bank name words or a pseudonym like 'Bank 7KQ2M3X'"},
                "state": {"type": "string", "description": "2-letter state code"},
                "top_n": {"type": "integer", "description": "1-25"},
                "shock_bp": {"type": "integer", "description": "rate rise in basis points, 0-600"},
                "duration_years": {"type": "number", "description": "securities duration in years, 0-15 (default 4)"},
                "run_pct": {"type": "number", "description": "% of uninsured deposits that leave, 0-100"},
                "default_pct": {"type": "number", "description": "% of loans that default, 0-50"},
                "lgd_pct": {"type": "number", "description": "loss given default %, 0-100 (default 40)"},
            },
            "required": ["query"],
        },
    },
}
SEARCH_SPEC = {
    "type": "function",
    "function": {
        "name": "search_guidance",
        "description": "Search the guidance library by words: Prompt Corrective Action (statute + FDIC enforcement manual), "
                       "cease-and-desist/consent orders, brokered deposits rule, 2006 interagency CRE concentration "
                       "guidance, FDIC interest-rate-risk FAQ and exam manual section 7.1, Fed OIG review of Silicon Valley "
                       "Bank, FDIC OIG and FDIC reviews of Signature Bank, CRS note on the systemic risk exception, FDIC "
                       "Resolutions Handbook, Crisis and Response ch. 4 (bank supervision 2008-2013), the SCOR off-site "
                       "model, 12 U.S.C. 1821 (incl. 1821(c)(5) grounds for closing a bank), 12 CFR 324.403 and the "
                       "pre-2015 325.103 (PCA capital categories), 12 CFR 337.7 (deposit rate caps), and research (Failing Banks; Monetary Tightening and Bank Fragility). Returns up to 6 "
                       "passages with title, page, url and text.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
}


def _rows(cur) -> list[dict]:
    cols = [d[0] for d in cur.description]
    out = []
    for r in cur.fetchall():
        out.append({c: (round(float(v), 4) if isinstance(v, float) or hasattr(v, "as_integer_ratio") and not isinstance(v, (int, bool))
                        else v.isoformat() if hasattr(v, "isoformat") else v) for c, v in zip(cols, r) if v is not None})
    return out


def _num(v, lo, hi) -> float:
    return max(lo, min(float(v), hi))


def query_args(name: str, kw: dict) -> list:
    """Arguments with defaults and bounds (the model's values are never put into SQL text)."""
    if name not in QUERIES:
        raise ValueError(f"unknown query {name}")
    args = []
    for p in QUERIES[name][2]:
        v = kw.get(p)
        if v is None or v == "":
            if p not in DEFAULTS or (p == "quarter" and name not in ("bank_profile", "remediation_plan")):
                raise ValueError(f"missing argument {p}")
            v = DEFAULTS[p]
        if p == "top_n":
            v = int(_num(v, 1, 25))
        elif p == "quarter":
            v = norm_quarter(v) if v else ""
        elif p == "state":
            v = str(v).strip().upper()[:2]
        elif p == "shock_bp":
            v = _num(v, 0, 600)
        elif p == "duration_years":
            v = _num(v, 0, 15)
        elif p in ("run_pct", "lgd_pct"):
            v = _num(v, 0, 100)
        elif p == "default_pct":
            v = _num(v, 0, 50)
        else:
            v = str(v).strip()[:60]
        args.append(v)
    return args


STOP = {"of", "the", "bank", "n.a.", "na", "and", "&", "national", "fsb", "state", "savings", "trust", "company"}


def name_words(bank: str) -> list[str]:
    """Up to 4 distinctive words of a bank name/pseudonym; each must appear (any order). Always 4 slots so the SQL
    text is fixed (unused slots match everything)."""
    words = [w for w in re.findall(r"[A-Za-z0-9'-]+", bank or "") if w.lower() not in STOP][:4]
    if not words:
        words = re.findall(r"[A-Za-z0-9'-]+", bank or "")[:1] or [""]
    return words + [""] * (4 - len(words))


NAME_SQL = "bank LIKE '%' + ? + '%' AND bank LIKE '%' + ? + '%' AND bank LIKE '%' + ? + '%' AND bank LIKE '%' + ? + '%'"


def bank_profile(conn, bank: str, quarter: str, lgd_pct: float = 40) -> dict:
    cur = conn.cursor()
    cur.execute(f"""SELECT TOP 1 * FROM ews.bank_quarter WHERE {NAME_SQL} AND (? = '' OR quarter = ?)
                   ORDER BY CASE WHEN bank = ? THEN 0 ELSE 1 END, report_date DESC""",
                name_words(bank) + [quarter, quarter, bank])
    rows = _rows(cur)
    if not rows:
        return {"note": "no matching bank/quarter (use find_bank)"}
    from common import detail_url, fdic_url
    row = {k: v for k, v in rows[0].items() if k not in ("bq", "bank_key") and not re.match(r"(loans|nc|nco)_[a-z]+_m$", k)}
    row["detail_url"] = detail_url(REPORT_URL, rows[0]["bank_key"], rows[0]["quarter"])
    if fdic_url(rows[0]["bank_key"]):
        row["fdic_url"] = fdic_url(rows[0]["bank_key"])
    if row.get("loss_to_critical_m") is not None and lgd_pct > 0:
        row["lgd_pct"] = lgd_pct
        row["defaulted_loans_to_fail_m"] = round(row["loss_to_critical_m"] / (lgd_pct / 100), 2)
    cur.execute("""SELECT k.label, f.value AS bank_value, k.op, f.threshold AS threshold_applied, k.camels, k.basis, k.supervisor,
                          k.bank AS bank_action, k.source_titles, k.source_urls
                   FROM ews.flag f JOIN ews.kpi k ON k.id = f.flag_id WHERE f.bq = ?
                   ORDER BY f.severity DESC""", [rows[0]["bq"]])
    flags = _rows(cur)
    note = None if flags or row.get("risk_score", 0) >= 80 else "red flags are listed for Elevated+ banks and banks that later failed"
    return {"bank": row, "red_flags": flags, **({"note": note} if note else {})}


LOAN_TYPES = {"cons": "Construction & land development", "cre": "Commercial real estate (nonfarm nonresidential)",
              "mf": "Multifamily", "res": "1-4 family residential", "ci": "Commercial & industrial", "con": "Consumer"}


def capital_to_reach(t1: float | None, assets: float | None, target: float) -> float | None:
    """New capital C such that (T1 + C) / (A + C) = target (raised capital lands on the balance sheet too)."""
    if t1 is None or not assets:
        return None
    return round(max(0.0, (target * assets - t1) / (1 - target)), 2)


def capital_status(lev: float | None) -> str:
    """Plain statement of where the leverage ratio sits, so a 0 'capital needed' is never misread."""
    if lev is None:
        return "Tier 1 leverage ratio not reported."
    pct = f"{lev:.1%}"
    if lev >= 0.05:
        return (f"Tier 1 leverage {pct} is ABOVE the 5% well-capitalized line, so no new capital is needed by this "
                "measure today; the risk is the losses still coming (see loss_to_critical_2pct_m and the loan book).")
    if lev >= 0.04:
        return f"Tier 1 leverage {pct} is between 4% and 5%: adequately but not well capitalized."
    if lev > 0.02:
        return f"Tier 1 leverage {pct} is BELOW the 4% line: undercapitalized under PCA."
    return f"Tier 1 leverage {pct} is at or below 2%: critically undercapitalized under PCA."


def remediation_plan(conn, bank: str, quarter: str, lgd_pct: float = 40) -> dict:
    """Everything a remediation plan needs for one bank-quarter: the red flags (bank value vs threshold, basis,
    supervisory step, bank action, sources), which loan books drive the problem, and the capital gap."""
    prof = bank_profile(conn, bank, quarter, lgd_pct)
    if "bank" not in prof:
        return prof
    b = prof["bank"]
    cur = conn.cursor()
    cur.execute(f"SELECT TOP 1 * FROM ews.bank_quarter WHERE bank = ? AND quarter = ?", [b["bank"], b["quarter"]])
    full = _rows(cur)[0]
    t1, assets = full.get("tier1_m"), full.get("assets_m")
    book = []
    for k, label in LOAN_TYPES.items():
        bal, nc, nco = full.get(f"loans_{k}_m"), full.get(f"nc_{k}_m"), full.get(f"nco_{k}_m")
        if not bal:
            continue
        book.append({"loan_type": label, "balance_m": bal, "share_of_loans": round(bal / full["loans_m"], 4) if full.get("loans_m") else None,
                     "noncurrent_m": nc, "noncurrent_pct_of_type": round(nc / bal, 4) if nc is not None else None,
                     "net_chargeoffs_annualized_m": nco, "chargeoff_rate_annualized": round(nco / bal, 4) if nco is not None else None,
                     "noncurrent_vs_tier1_capital": round(nc / t1, 4) if nc is not None and t1 and t1 > 0 else None})
    book.sort(key=lambda r: -(r["noncurrent_m"] or 0))
    cap = {"tier1_capital_m": t1, "assets_m": assets, "tier1_leverage_ratio": full.get("leverage_ratio"),
           "loss_to_critical_2pct_m": full.get("loss_to_critical_m"), "loss_to_undercapitalized_4pct_m": full.get("loss_to_undercap_m"),
           "capital_to_reach_4pct_m": capital_to_reach(t1, assets, 0.04),
           "capital_to_reach_5pct_well_capitalized_m": capital_to_reach(t1, assets, 0.05),
           "capital_math": "new capital C with (Tier 1 + C) / (assets + C) = target; Tier 1 stands in for tangible equity",
           "capital_status": capital_status(full.get("leverage_ratio"))}
    return {"bank": b, "red_flags": prof["red_flags"], "loan_book": book, "capital": cap,
            "tier_action": full.get("tier_action"),
            "plan_frame": "Draft in phases: now (0-30 days), next 90 days, 12 months. Tie each step to a red flag or loan "
                          "book above, say whether the supervisor or the bank acts, and cite the flag's sources. For a bank "
                          "that later failed this is a hindsight exercise: don't claim the plan would have saved it.",
            **({"note": prof["note"]} if prof.get("note") else {})}


def scenario(conn, quarter, shock_bp, duration_years, run_pct, default_pct, lgd_pct, top_n, state) -> dict:
    s, d, r, dr, lgd = shock_bp / 10000, duration_years, run_pct / 100, default_pct / 100, lgd_pct / 100
    loss_args = [d, s, dr, lgd]
    base = f"""WITH x AS (
        SELECT b.bank, b.state, b.tier, b.rank_in_quarter, b.assets_m, b.outcome,
               {_ROW_LOSS} AS loss_m, b.equity_m, b.uninsured_m * ? AS outflow_m,
               b.cash_m + (b.afs_fv_m + b.htm_fv_m) * (1 - ? * ?) AS liquid_m
        FROM ews.bank_quarter b WHERE b.quarter = ? AND (? = '' OR b.state = ?) AND b.equity_m IS NOT NULL),
      y AS (SELECT *, (equity_m - loss_m) / NULLIF(assets_m - loss_m, 0) AS capital_after,
                      CASE WHEN outflow_m > liquid_m THEN outflow_m - liquid_m ELSE 0 END AS run_shortfall_m FROM x)"""
    params = loss_args + [r, d, s, quarter, state, state]
    cur = conn.cursor()
    cur.execute(base + """ SELECT COUNT(*) AS banks, SUM(CASE WHEN capital_after <= 0.02 THEN 1 ELSE 0 END) AS below_2pct,
                  SUM(CASE WHEN capital_after <= 0.02 THEN assets_m ELSE 0 END) AS assets_below_2pct_m,
                  SUM(CASE WHEN run_shortfall_m > 0 THEN 1 ELSE 0 END) AS cannot_cover_run,
                  SUM(loss_m) AS total_loss_m FROM y""", params)
    summary = _rows(cur)
    cur.execute(base + f""" SELECT TOP ({int(top_n)}) bank, state, tier, rank_in_quarter, assets_m, ROUND(capital_after, 4) AS capital_after,
                  ROUND(run_shortfall_m, 1) AS run_shortfall_m, outcome FROM y ORDER BY CASE WHEN capital_after IS NULL THEN 1 ELSE 0 END, capital_after""", params)
    return {"assumptions": {"quarter": quarter, "shock_bp": shock_bp, "duration_years": d, "run_pct": run_pct,
                            "default_pct": default_pct, "lgd_pct": lgd_pct,
                            "fails_if": "capital after scenario <= 2% of assets (PCA critically undercapitalized line)",
                            "capital_after": "(equity - hidden HTM losses - duration x rate rise x securities - defaults x LGD) / assets"},
            "summary": summary, "weakest": add_links(conn, _rows(cur), quarter)}


REPORT_URL = os.environ.get("EWS_REPORT_URL", "")   # https://app.powerbi.com/groups/<ws>/reports/<report>


def add_links(conn, rows: list[dict], quarter: str = "") -> list[dict]:
    """Give every bank row its Power BI bank-detail link (and, for failed banks, the FDIC record). Built here from
    the stored bank key, never by the model; answers may only use URLs that appear in tool results."""
    from common import detail_url, fdic_url
    names = sorted({r["bank"] for r in rows if r.get("bank")})[:60]
    if not names:
        return rows
    cur = conn.cursor()
    cur.execute(f"SELECT DISTINCT bank, bank_key FROM ews.bank_quarter WHERE bank IN ({', '.join('?' * len(names))})", names)
    keys = {b: k for b, k in cur.fetchall()}
    for r in rows:
        k = keys.get(r.get("bank"))
        if not k:
            continue
        q = r.get("quarter") or quarter or r.get("last_quarter") or ""
        r["detail_url"] = detail_url(REPORT_URL, k, q)
        if fdic_url(k):
            r["fdic_url"] = fdic_url(k)
    return rows


def get_data(conn, query: str, **kw) -> str:
    try:
        args = query_args(query, kw)
    except (ValueError, TypeError) as e:
        return json.dumps({"error": str(e)})
    if query == "bank_profile":
        return json.dumps({"query": query, **bank_profile(conn, *args)}, default=str, ensure_ascii=False)
    if query == "scenario":
        return json.dumps({"query": query, **scenario(conn, *args)}, default=str, ensure_ascii=False)
    if query == "remediation_plan":
        return json.dumps({"query": query, **remediation_plan(conn, *args)}, default=str, ensure_ascii=False)
    sql = QUERIES[query][1]
    if "{NAME}" in sql:   # bank -> 4 word slots (fixed SQL text, values as parameters)
        sql, args = sql.replace("{NAME}", NAME_SQL), name_words(args[0]) + args[1:]
    cur = conn.cursor()
    cur.execute(sql, args)
    rows = add_links(conn, _rows(cur)[:60], kw.get("quarter") and norm_quarter(kw["quarter"]) or "")
    return json.dumps({"query": query, "rows": rows[:60], **({"note": "no rows"} if not rows else {})}, default=str,
                      ensure_ascii=False)


def search_guidance(conn, query: str) -> str:
    q = " ".join(re.findall(r"[A-Za-z0-9&'-]+", query or ""))[:200]
    if not q:
        return json.dumps({"error": "empty query"})
    cur = conn.cursor()
    cur.execute("""SELECT TOP 6 p.title, p.page, p.url, p.text FROM FREETEXTTABLE(ews.passage, (title, text), ?) k
                   JOIN ews.passage p ON p.passage_id = k.[KEY] ORDER BY k.RANK DESC""", [q])
    rows = _rows(cur)
    return json.dumps({"results": rows, **({"note": "no matching passages"} if not rows else {})}, ensure_ascii=False)


# ------------------------------------------------------------------ answer checks (sibling project's agent)
def _norm(s: str) -> str:
    s = s.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    return " ".join(re.sub(r"[^\w%$.,'/-]+", " ", s.lower()).split())


def quoted_spans(answer: str) -> list[str]:
    spans, i, n = [], 0, len(answer)
    while i < n:
        c = answer[i]
        if c in '"“':
            j = answer.find('"' if c == '"' else "”", i + 1)
            if j == -1:
                break
            spans.append(answer[i + 1:j])
            i = j + 1
        else:
            i += 1
    return spans


def verify_quotes(answer: str, evidence: list[str]) -> list[dict]:
    docs = []
    for e in evidence:
        try:
            e = json.dumps(json.loads(e), ensure_ascii=False)
        except ValueError:
            pass
        docs.append(_norm(e))
    out = []
    for q in quoted_spans(answer):
        if len(q.split()) < 4 or "\n" in q.strip():
            continue
        pieces = [p for p in (_norm(p.strip(" .,;:")) for p in re.split(r"\.\.\.|…", q)) if p]

        def in_order(doc: str) -> bool:
            pos = 0
            for p in pieces:
                k = doc.find(p, pos)
                if k < 0:
                    return False
                pos = k + len(p)
            return True
        out.append({"quote": q, "verified": bool(pieces) and any(in_order(d) for d in docs)})
    return out


_UNITS = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}
_NUM = re.compile(r"(\$)?\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(\s?%|\s?(?:thousand|million|billion|trillion)\b|\s?[MB]\b)?", re.I)


def verify_figures(answer: str, evidence: list[str]) -> list[dict]:
    """Each money amount / percentage / large number must match a tool number (data is in $ millions; ratios are
    fractions, shown as %). Years, ranks, page numbers, quarters and small counts are skipped."""
    have = []
    for e in evidence:
        for m in re.finditer(r"-?\d[\d,]*\.?\d*(?:e-?\d+)?", e):
            try:
                have.append(abs(float(m.group().replace(",", "").rstrip("."))))
            except ValueError:
                pass
    text = re.sub(r"\bp{1,2}\.\s?\d+(?:\s?[,-]\s?\d+)*|\b\d{4}\s?Q[1-4]\b|#\d+", " ", _URL.sub(" ", answer))   # URLs: verify_links
    out = []
    for m in _NUM.finditer(text):
        dollar, raw, unit = m.group(1), m.group(2), (m.group(3) or "").strip().lower()
        unit = {"m": "million", "b": "billion"}.get(unit, unit)
        v = float(raw.replace(",", ""))
        is_pct, scale = unit == "%", _UNITS.get(unit, 1.0)
        if not dollar and not unit and ("," not in raw and v < 1000 and "." not in raw):
            continue
        if not dollar and not unit and 1900 <= v <= 2100 and "." not in raw:
            continue
        dec = len(raw.split(".")[1]) if "." in raw else 0
        tgt = v * scale
        tol_rel = 0.5 * 10 ** -dec / max(v, 1e-9) + 0.005           # rounding to the digits shown, +0.5%
        ok = (tgt == 0 and 0.0 in have) \
            or any(h and abs(tgt - h * k) <= tol_rel * tgt + 1e-9 for h in have for k in (1, 1e3, 1e6, 1e9)) \
            or (is_pct and any(abs(v - h * 100) <= 10 ** -dec + 1e-9 for h in have if h <= 20)) \
            or (is_pct and any(abs(v - h) <= 10 ** -dec + 1e-9 for h in have))
        out.append({"figure": m.group(0).strip(), "verified": ok})
    return out


_URL = re.compile(r"https?://[^\s)\]>\"]+")   # Power BI filter links contain ' quotes, so they're allowed


def verify_links(answer: str, evidence: list[str]) -> list[dict]:
    """Every URL in the answer must appear verbatim in a tool result (no invented, edited or injected links)."""
    have = set()
    for e in evidence:
        have.update(u.rstrip(".,;") for u in _URL.findall(e.replace("\\/", "/")))
    return [{"url": u, "verified": u in have} for u in dict.fromkeys(x.rstrip(".,;") for x in _URL.findall(answer))]


# ------------------------------------------------------------------ Foundry
def agents_client():
    from azure.ai.agents import AgentsClient
    from azure.identity import DefaultAzureCredential
    return AgentsClient(endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"], credential=DefaultAzureCredential())


def create() -> str:
    from azure.ai.agents.models import FunctionToolDefinition

    from common import ROOT
    cli = agents_client()
    tools = [FunctionToolDefinition(function=DATA_SPEC["function"]), FunctionToolDefinition(function=SEARCH_SPEC["function"])]
    existing = next((a for a in cli.list_agents() if a.name == AGENT_NAME), None)
    kwargs = dict(model=MODEL, name=AGENT_NAME, instructions=INSTRUCTIONS, tools=tools, temperature=0.1)
    agent = cli.update_agent(existing.id, **kwargs) if existing else cli.create_agent(**kwargs)
    env = ROOT / ".env"
    lines = [l for l in env.read_text().splitlines() if not l.startswith("EWS_AGENT_ID=")] + [f"EWS_AGENT_ID={agent.id}"]
    env.write_text("\n".join(lines) + "\n")
    os.environ["EWS_AGENT_ID"] = agent.id
    print(f"agent {agent.name}: {agent.id} ({'updated' if existing else 'created'})")
    return agent.id


TOOLS = {"get_data": get_data, "search_guidance": search_guidance}


def _parse(e: str):
    try:
        return json.loads(e)
    except ValueError:
        return e


def ask(question: str, history: list[dict] | None = None, conn=None, verbose: bool = True) -> dict:
    """One question (plus optional earlier turns) -> answer, tool calls, checks, tokens, cost. Threads are deleted."""
    from azure.ai.agents.models import RunStatus, ToolOutput

    from common import connect_sql
    t0 = time.perf_counter()
    cli = agents_client()
    conn = conn or connect_sql()
    thread = cli.threads.create(metadata={"app": "bank-risk-analyst"})
    for turn in (history or [])[-6:]:
        if turn.get("role") in ("user", "assistant") and turn.get("content"):
            cli.messages.create(thread_id=thread.id, role=turn["role"], content=str(turn["content"])[:2000])
    cli.messages.create(thread_id=thread.id, role="user", content=question)
    def start_run():
        return cli.runs.create(thread_id=thread.id, agent_id=os.environ["EWS_AGENT_ID"],
                               max_completion_tokens=int(os.environ.get("ASK_MAX_COMPLETION", "2500")))
    run = start_run()
    calls, evidence, retries = [], [], 0
    while True:
        if run.status not in (RunStatus.QUEUED, RunStatus.IN_PROGRESS, RunStatus.REQUIRES_ACTION):
            # the deployment's tokens-per-minute cap can fail a run: wait and run again (twice at most)
            if run.status == RunStatus.FAILED and "rate_limit" in str(run.last_error).lower() and retries < 2:
                retries += 1
                time.sleep(20 * retries)
                calls, evidence = [], []
                run = start_run()
                continue
            break
        if run.status == RunStatus.REQUIRES_ACTION:
            outs = []
            for tc in run.required_action.submit_tool_outputs.tool_calls:
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except ValueError:
                    args = {}
                if name in QUERIES:
                    args, name = {"query": name, **args}, "get_data"
                calls.append({"tool": name, **args})
                if verbose:
                    print(f"  -> {name} {args}", file=sys.stderr)
                fn = TOOLS.get(name)
                try:
                    out = fn(conn, **args) if fn else json.dumps({"error": f"unknown tool {name}"})
                except Exception as e:  # noqa: BLE001 - tool errors go back to the model
                    out = json.dumps({"error": f"{type(e).__name__}: {str(e)[:300]}"})
                evidence.append(out)
                outs.append(ToolOutput(tool_call_id=tc.id, output=out))
            run = cli.runs.submit_tool_outputs(thread_id=thread.id, run_id=run.id, tool_outputs=outs)
        else:
            time.sleep(1.0)
            run = cli.runs.get(thread_id=thread.id, run_id=run.id)
    text = cli.messages.get_last_message_text_by_role(thread_id=thread.id, role="assistant")
    answer = text.text.value if text else ""
    if not answer.strip():
        answer = ("The analyst ran out of room before finishing this answer. Try a narrower question, for example one "
                  "bank or one state at a time.")
    links = verify_links(answer, evidence)
    for bad in [x["url"] for x in links if not x["verified"]]:   # never pass on a URL that no tool returned
        answer = answer.replace(bad, "[link removed]")
    usage = getattr(run, "usage", None)
    try:
        cli.threads.delete(thread.id)
    except Exception as e:  # noqa: BLE001
        print(f"thread delete failed: {e}", file=sys.stderr)
    tokens = {"prompt": getattr(usage, "prompt_tokens", None), "completion": getattr(usage, "completion_tokens", None)}
    usd = round(((tokens["prompt"] or 0) * 0.40 + (tokens["completion"] or 0) * 1.60) / 1e6, 5)   # gpt-4.1-mini list
    return {"question": question, "status": str(run.status).split(".")[-1].lower(), "answer": answer,
            "tool_calls": calls, "quotes": verify_quotes(answer, evidence + [question]), "links": links,
            "evidence": [{**c, "output": _parse(e)} for c, e in zip(calls, evidence)],
            "figures": verify_figures(answer, evidence + [question, INSTRUCTIONS]) if evidence else [], "tokens": tokens, "usd": usd,
            "error": str(run.last_error) if run.last_error else None, "seconds": round(time.perf_counter() - t0, 1)}


def main() -> None:
    from common import load_env
    load_env()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "ask"
    if cmd == "create":
        create()
    else:
        r = ask(" ".join(sys.argv[2:]) or "Which banks looked most at risk in 2008 Q4, and why?")
        print(r["answer"])
        print("\n" + json.dumps({k: r[k] for k in ("tool_calls", "quotes", "figures", "tokens", "usd", "seconds")},
                                default=str), file=sys.stderr)


if __name__ == "__main__":
    main()
