"""
Coverage Days — how many days of supply does current inventory represent?

Extracted from ddmrp_coverage_days module.

coverage_days = on_hand / ADU

Simple but critical for executive visibility and risk triage.
A buffer with 2 days of coverage and a 10-day DLT is in serious danger.
"""

import pandas as pd


def compute_coverage_days(available_qty: float, adu: float) -> float:
    """
    Days of inventory coverage at current ADU rate.

    Returns 0.0 if ADU is zero (avoids division by zero).
    Returns float('inf') conceptually but capped to 999 for practical use
    when stock exists but there is no demand.
    """
    if adu <= 0:
        return 999.0 if available_qty > 0 else 0.0
    return available_qty / adu


def add_coverage_days(df: pd.DataFrame, qty_col: str = "on_hand", adu_col: str = "adu") -> pd.DataFrame:
    """
    Add coverage_days column to a buffer DataFrame.

    Also adds coverage_vs_dlt: ratio of coverage days to DLT.
    Values < 1.0 mean inventory won't last until next replenishment arrives.
    """
    df = df.copy()
    df["coverage_days"] = df.apply(
        lambda r: compute_coverage_days(r[qty_col], r[adu_col]), axis=1
    )
    if "dlt" in df.columns:
        df["coverage_vs_dlt"] = df.apply(
            lambda r: r["coverage_days"] / r["dlt"] if r["dlt"] > 0 else None,
            axis=1,
        )
    return df
