"""
Replenishment Recommender — extracted from make_procurement_buffer.py.

Generates actionable replenishment recommendations from buffer state.

The DDMRP replenishment logic is simple but powerful:
  1. Trigger: NFP < top_of_yellow
  2. Quantity: top_of_green - NFP - qty_in_progress

The recommender operates on a pandas DataFrame of buffers (already enriched
by NetFlowEngine) and returns only the buffers that need replenishment,
with the recommended order quantity after applying constraints.
"""

import pandas as pd
from engine.replenishment.constraints import apply_all_constraints


def should_replenish(nfp: float, top_of_yellow: float) -> bool:
    """
    Replenishment trigger: true when NFP has fallen below the yellow zone.

    This means: "the combined on-hand + pipeline is insufficient to cover
    expected demand through the full replenishment cycle."
    """
    return nfp < top_of_yellow


def compute_recommended_qty(
    nfp: float,
    top_of_green: float,
    qty_in_progress: float = 0.0,
    moq: float = 0.0,
    rounding_unit: float = 1.0,
    max_order_qty: float = 0.0,
    storage_limit: float = 0.0,
    current_qty: float = 0.0,
    incoming_short_term_qty: float = 0.0,
) -> float:
    """
    Compute how much to order for a single buffer.

    Base formula:
        raw_qty = top_of_green - NFP - qty_in_progress

    qty_in_progress: open POs / MOs already created but not yet received —
    subtracting avoids double-ordering.

    Then apply purchasing/storage constraints.
    """
    raw_qty = top_of_green - nfp - qty_in_progress
    if raw_qty <= 0:
        return 0.0
    return apply_all_constraints(
        qty=raw_qty,
        moq=moq,
        rounding_unit=rounding_unit,
        max_order_qty=max_order_qty,
        storage_limit=storage_limit,
        current_qty=current_qty,
        incoming_short_term_qty=incoming_short_term_qty,
    )


def batch_replenishment(
    df: pd.DataFrame,
    qty_in_progress_col: str = "qty_in_progress",
    moq_col: str = "moq",
    rounding_col: str = "rounding_unit",
    max_order_qty_col: str = "max_order_qty",
    storage_limit_col: str = "storage_limit",
) -> pd.DataFrame:
    """
    Apply replenishment logic to all buffers in a DataFrame.

    Expects the DataFrame to already contain NFP columns (from NetFlowEngine):
      nfp, top_of_yellow, top_of_green, on_hand, replenishment_needed

    Optional constraint columns (will default to 0 if missing):
      qty_in_progress, moq, rounding_unit, max_order_qty, storage_limit

    Returns only the rows where replenishment is triggered,
    with an additional column: recommended_qty
    """
    df = df.copy()

    for col, default in [
        (qty_in_progress_col, 0.0),
        (moq_col, 0.0),
        (rounding_col, 1.0),
        (max_order_qty_col, 0.0),
        (storage_limit_col, 0.0),
    ]:
        if col not in df.columns:
            df[col] = default

    if "replenishment_needed" not in df.columns:
        df["replenishment_needed"] = df["nfp"] < df["top_of_yellow"]

    to_replenish = df[df["replenishment_needed"]].copy()

    to_replenish["recommended_qty"] = to_replenish.apply(
        lambda r: compute_recommended_qty(
            nfp=r["nfp"],
            top_of_green=r["top_of_green"],
            qty_in_progress=r[qty_in_progress_col],
            moq=r[moq_col],
            rounding_unit=r[rounding_col],
            max_order_qty=r[max_order_qty_col],
            storage_limit=r[storage_limit_col],
            current_qty=r["on_hand"],
        ),
        axis=1,
    )

    return to_replenish[to_replenish["recommended_qty"] > 0].reset_index(drop=True)
