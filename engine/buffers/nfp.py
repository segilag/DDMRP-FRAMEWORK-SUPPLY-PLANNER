"""
Net Flow Position (NFP) Engine — batch processing on pandas DataFrames.

NFP is the key real-time signal in DDMRP execution:
    NFP = on_hand_unreserved + incoming_within_dlt - qualified_demand

It answers: "If we receive everything already ordered within our lead time
and ship everything already committed, where will inventory land?"

This engine operates on a DataFrame of buffers and enriches it with:
  - nfp
  - nfp_pct (relative to top_of_green)
  - planning_priority  (green / yellow / red)
  - execution_priority (green / yellow / red)
  - replenishment_needed (bool)
"""

import pandas as pd
from engine.buffers.buffer import (
    compute_planning_priority,
    compute_execution_priority,
    compute_nfp_percent,
)

REQUIRED_COLUMNS = {
    "buffer_id",
    "on_hand",
    "incoming_dlt_qty",
    "qualified_demand",
    "top_of_red",
    "top_of_yellow",
    "top_of_green",
}


def compute_nfp(
    on_hand: float,
    incoming_dlt_qty: float,
    qualified_demand: float,
) -> float:
    """
    Net Flow Position for a single buffer.

    on_hand:          unreserved physical stock at the buffer location
    incoming_dlt_qty: open supply orders arriving within the DLT window
    qualified_demand: confirmed outbound demand (orders + spikes)
    """
    return on_hand + incoming_dlt_qty - qualified_demand


class NetFlowEngine:
    """
    Batch NFP calculator operating on a pandas DataFrame of buffers.

    Input DataFrame must contain columns: on_hand, incoming_dlt_qty,
    qualified_demand, top_of_red, top_of_yellow, top_of_green.

    Optional: buffer_id for identification.
    """

    def run(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Enrich the buffer DataFrame with NFP metrics and priorities.

        Returns the same DataFrame with added columns:
          nfp, nfp_pct, planning_priority, execution_priority, replenishment_needed
        """
        self._validate(df)
        result = df.copy()

        result["nfp"] = (
            result["on_hand"]
            + result["incoming_dlt_qty"]
            - result["qualified_demand"]
        )

        result["nfp_pct"] = result.apply(
            lambda r: compute_nfp_percent(r["nfp"], r["top_of_green"]),
            axis=1,
        )

        result["planning_priority"] = result.apply(
            lambda r: compute_planning_priority(
                r["nfp"], r["top_of_yellow"], r["top_of_red"]
            ),
            axis=1,
        )

        result["execution_priority"] = result.apply(
            lambda r: compute_execution_priority(r["on_hand"], r["top_of_red"]),
            axis=1,
        )

        result["replenishment_needed"] = result["nfp"] < result["top_of_yellow"]

        return result

    def _validate(self, df: pd.DataFrame) -> None:
        missing = REQUIRED_COLUMNS - set(df.columns)
        if missing:
            raise ValueError(f"DataFrame missing required columns: {missing}")

    def summary(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Return a concise summary with only the most relevant columns
        for executive visibility.
        """
        enriched = self.run(df)
        cols = [
            c for c in [
                "buffer_id", "product_id", "on_hand", "nfp", "nfp_pct",
                "top_of_red", "top_of_yellow", "top_of_green",
                "planning_priority", "execution_priority", "replenishment_needed",
            ]
            if c in enriched.columns
        ]
        return enriched[cols].sort_values("planning_priority", ascending=True)
