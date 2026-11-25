"""Guidance library for the analyst agent: public FDIC / interagency / inspector-general / research documents,
split into passages with page numbers so every answer can cite (title, page, url).

    python src/guidance.py     # data/raw/guidance/* (cached) -> data/processed/passages.parquet

Sources are kpis.SOURCES (the same list the indicators cite). PDF text via pypdf (local, free); HTML pages by
stripping tags. Downloaded files are untrusted data: parsed only, never executed.
"""
from __future__ import annotations

import hashlib
import html
import re
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kpis import SOURCES  # noqa: E402
from sources import PROCESSED, RAW, USER_AGENT  # noqa: E402

DIR = RAW / "guidance"
MAX_CHARS = 1500
MIN_PASSAGES = 2      # every loaded source must yield real text (svb_mlr, a 2-page summary, gives 3)
# Not fetchable as a document (publisher page / paywall): use the open working-paper PDF instead.
FETCH_URL = {"jmps": "https://www.nber.org/system/files/working_papers/w31048/w31048.pdf",
             "clv": "https://www.nber.org/system/files/working_papers/w32907/w32907.pdf",
             "cole_white": None}   # journal article: cited, not loaded
MAX_PAGES = {"jmps": 40, "clv": 45, "sbny_mlr": 80, "scor": 40}   # skip appendices / tables


def fetch(key: str, url: str) -> Path | None:
    url = FETCH_URL.get(key, url)
    if url is None:
        return None
    DIR.mkdir(parents=True, exist_ok=True)
    tag = hashlib.sha1(url.encode()).hexdigest()[:8]          # cache keyed by URL: a changed source re-downloads
    existing = list(DIR.glob(f"{key}-{tag}.*"))
    if existing:
        return existing[0]
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=120)
    r.raise_for_status()
    ext = ".pdf" if r.content[:4] == b"%PDF" else ".html"
    out = DIR / f"{key}-{tag}{ext}"
    out.write_bytes(r.content)
    return out


def chunks(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    out, cur = [], ""
    for sent in re.split(r"(?<=[.;:])\s+", text):
        if len(cur) + len(sent) > MAX_CHARS and cur:
            out.append(cur.strip())
            cur = ""
        cur += sent + " "
    if cur.strip():
        out.append(cur.strip())
    return [c for c in out if len(c) > 200 and sum(ch.isalpha() for ch in c) / len(c) > 0.6]


def pages(path: Path, key: str) -> list[tuple[int, str]]:
    if path.suffix == ".pdf":
        from pypdf import PdfReader
        r = PdfReader(str(path))
        n = min(len(r.pages), MAX_PAGES.get(key, 200))
        return [(i + 1, r.pages[i].extract_text() or "") for i in range(n)]
    s = path.read_text(errors="ignore")
    s = re.sub(r"(?is)<(script|style|nav|header|footer)[^>]*>.*?</\1>", " ", s)
    return [(1, html.unescape(re.sub(r"<[^>]+>", " ", s)))]


def build() -> pd.DataFrame:
    rows = []
    for key, (title, url) in SOURCES.items():
        try:
            p = fetch(key, url)
        except requests.RequestException as e:
            print(f"  skip {key}: {e}")
            continue
        if p is None:
            continue
        n = 0
        for page, text in pages(p, key):
            for c in chunks(text):
                rows.append({"source_key": key, "title": title, "url": url, "page": page, "text": c,
                             "sha": hashlib.sha1(c.encode()).hexdigest()})
                n += 1
        print(f"{key:12} {n:5} passages  {title[:70]}")
    df = pd.DataFrame(rows).drop_duplicates("sha").drop(columns="sha")
    # quality gate: a blocked download (bot-check page) or an empty parse must fail loudly, not become a "source"
    counts = df.groupby("source_key").size()
    bad = [k for k in SOURCES if FETCH_URL.get(k, SOURCES[k][1]) is not None and counts.get(k, 0) < MIN_PASSAGES]
    junk = df["text"].str.contains(r"Request Access|Access Denied|enable JavaScript|captcha", case=False, regex=True)
    if bad or junk.any():
        raise SystemExit(f"guidance gate: too few passages for {bad}; bot/blocked pages in "
                         f"{sorted(df.loc[junk, 'source_key'].unique())}")
    PROCESSED.mkdir(parents=True, exist_ok=True)
    df.to_parquet(PROCESSED / "passages.parquet", index=False)
    return df


if __name__ == "__main__":
    print(len(build()), "passages")
