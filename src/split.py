"""Leakage-free splits. Default = time: train only on rows whose outcome was KNOWN at prediction time.

A row's label is known once its outcome window has closed (window_end). To predict quarter Q we can use
it from Q.available on, so training rows need window_end <= Q.available. That rule alone stops the
model from learning from failures that happen after the prediction date.

The random bank-quarter split is kept ONLY as the leaky contrast: the same bank appears in train and
test one quarter apart, and future failures leak backward into training.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def time_split(panel: pd.DataFrame, test_start: str, test_end: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train = labeled rows resolved before the first test report was public; test = REPDTE in range."""
    lab = panel[panel["labeled"]]
    test = lab[(lab["REPDTE"] >= test_start) & (lab["REPDTE"] <= test_end)]
    if test.empty:
        raise ValueError(f"no labeled rows in {test_start}..{test_end}")
    cutoff = test["available"].min()
    train = lab[lab["window_end"] <= cutoff]
    return train, test


def walk_forward(panel: pd.DataFrame, years: list[int]):
    """One fold per test year (expanding training window). Yields (year, train, test)."""
    for y in years:
        tr, te = time_split(panel, f"{y}-01-01", f"{y}-12-31")
        yield y, tr, te


def random_split(panel: pd.DataFrame, test_frac: float = 0.25, seed: int = 7):
    """LEAKY contrast only (see module docstring)."""
    lab = panel[panel["labeled"]]
    rng = np.random.default_rng(seed)
    m = rng.random(len(lab)) < test_frac
    return lab[~m], lab[m]


def group_split(panel: pd.DataFrame, test_frac: float = 0.25, seed: int = 7):
    """Banks held out (no bank in both sides) but time NOT respected: a middle-ground contrast."""
    lab = panel[panel["labeled"]]
    certs = lab["CERT"].unique()
    rng = np.random.default_rng(seed)
    test_certs = set(rng.choice(certs, int(len(certs) * test_frac), replace=False))
    m = lab["CERT"].isin(test_certs)
    return lab[~m], lab[m]
