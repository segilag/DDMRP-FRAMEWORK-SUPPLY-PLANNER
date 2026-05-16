"""
Flow Index Grouping — demand frequency classification.

Extracted from ddmrp_report_part_flow_index module.

The Part Flow Index (PFI) groups items by how frequently they are demanded.
High-frequency items behave differently from slow-movers and may need
different buffer profiles, ADU methods, or review cycles.

Equivalent to the "V" dimension in ABC/XYZ analysis.
"""

from __future__ import annotations
from dataclasses import dataclass


@dataclass
class FlowIndexGroup:
    name: str
    lower_range: float   # inclusive
    upper_range: float   # exclusive (except last group)
    description: str = ""


DEFAULT_GROUPS = [
    FlowIndexGroup("Very High Flow",  80.0, float("inf"), "Ordered almost every day"),
    FlowIndexGroup("High Flow",       50.0, 80.0,         "Ordered frequently"),
    FlowIndexGroup("Medium Flow",     20.0, 50.0,         "Ordered regularly"),
    FlowIndexGroup("Low Flow",         5.0, 20.0,         "Ordered occasionally"),
    FlowIndexGroup("Very Low Flow",    0.0,  5.0,         "Slow mover / intermittent"),
]


def assign_flow_index_group(
    demand_frequency: float,
    groups: list[FlowIndexGroup] = None,
) -> str:
    """
    Assign an item to a flow index group based on demand frequency.

    demand_frequency: % of days in the analysis window that had demand
                      (e.g., 65.0 means demand on 65% of days).

    Returns the group name, or "Unclassified" if no match.
    """
    if groups is None:
        groups = DEFAULT_GROUPS

    for group in sorted(groups, key=lambda g: g.lower_range, reverse=True):
        if demand_frequency >= group.lower_range:
            return group.name
    return "Unclassified"


def compute_demand_frequency(demand_series, horizon_days: int) -> float:
    """
    Compute demand frequency as % of days with non-zero demand.

    demand_series: daily demand values (pandas Series or list)
    horizon_days:  analysis window length

    Returns a float 0–100.
    """
    import pandas as pd
    if isinstance(demand_series, list):
        demand_series = pd.Series(demand_series)
    recent = demand_series.iloc[-horizon_days:] if len(demand_series) >= horizon_days else demand_series
    days_with_demand = (recent > 0).sum()
    total_days = len(recent) if len(recent) > 0 else horizon_days
    return float(days_with_demand / total_days * 100)
