# Scope and publication rules

This is a historical research project. It asks whether a bank's public quarterly financial reports could
have warned of its failure, using only information available at the time. It does **not** rate banks that
are open today.

## Hard rules

1. **Nothing after 2023.** Call Reports are downloaded through 2023Q4, failures through 2023-12-31, and the
   last quarter that gets scored is 2022Q4 (for the 2023 case study). No model is applied to 2024+ data,
   and no current watch list is published. The constants are in `src/sources.py` and are tested.
   **One exception, pre-registered:** the forward test (`docs/FORWARD_TEST.md`, `src/forward.py`) scores
   reports from 2023 Q4 through 2025 Q3 with the model frozen at the end of 2023, and only after each
   report's one-year outcome window has closed. Its data stays in `data/raw/forward`, separate from the
   study. Results are published only as totals plus the named banks that failed. There are no per-bank rows
   for survivors, not even pseudonyms, and nothing in SQL, Power BI or the chat.
2. **Only banks that failed are named.** The modeling panel holds FDIC certificate numbers only, with no
   names. Names come from the FDIC failures table and are joined only for banks that actually failed. A
   bank that scored as risky but did *not* fail (a false positive) is never named, not even historically.
   Those are aggregate counts.
3. **Research tone.** Results are framed as "what the public data showed at the time," with uncertainty.
   There are no causal claims about any specific institution beyond what the public record says (FDIC
   failure data, published inspector-general reviews, academic work).
4. **Not affiliated.** The project uses public data from the FDIC, FFIEC and FRED. It is not affiliated
   with or endorsed by any agency or firm.
5. **Neutral framing.** Tracked files must pass `tools/neutral_check.sh`, which uses a private term list
   that is not tracked.

## Why these rules

A published ranking of open banks as "likely to fail" could feed the dynamic this project studies: in
2023, uninsured depositors ran within hours. Historical scope keeps the work useful as research, since it
tests what signals existed and how early, without that risk.
