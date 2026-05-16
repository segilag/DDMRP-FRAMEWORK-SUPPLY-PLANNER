"""
Average Daily Usage (ADU) — demand signal calculation.

ADU is the single most important input to DDMRP buffer sizing.
It answers: "how many units per day does this item consume on average?"

Four methods extracted from product_adu_calculation_method.py:
  - fixed:   manual constant (no data needed)
  - past:    average over historical demand window
  - future:  average over forecasted demand window
  - blended: weighted mix of past + future
"""

import pandas as pd


def adu_fixed(fixed_value: float) -> float:
    """Static ADU set by the planner. Used when demand is stable and known."""
    return max(0.0, fixed_value)


def adu_past(
    demand_history: pd.Series,
    horizon_days: int,
) -> float:
    """
    ADU from historical consumption.

    demand_history: time-indexed Series of daily demand quantities.
    horizon_days:   how many past days to average over.

    Returns 0.0 if no data or horizon is zero.
    """
    if horizon_days <= 0 or demand_history.empty:
        return 0.0
    total = demand_history.iloc[-horizon_days:].sum()
    return float(total) / horizon_days


def adu_future(
    demand_forecast: pd.Series,
    horizon_days: int,
) -> float:
    """
    ADU from demand forecasts or pending orders.

    demand_forecast: time-indexed Series of expected daily demand.
    horizon_days:    how many future days to look ahead.

    Returns 0.0 if no forecast or horizon is zero.
    """
    if horizon_days <= 0 or demand_forecast.empty:
        return 0.0
    total = demand_forecast.iloc[:horizon_days].sum()
    return float(total) / horizon_days


def adu_blended(
    past_adu: float,
    future_adu: float,
    past_weight: float,
    future_weight: float,
) -> float:
    """
    Weighted combination of past and future ADU.

    Weights should sum to 1.0 but the function normalises them if they don't.
    Operational rationale: blending avoids over-reacting to either stale
    history or unreliable forecasts.
    """
    total_weight = past_weight + future_weight
    if total_weight == 0:
        return 0.0
    return (past_adu * past_weight + future_adu * future_weight) / total_weight


def compute_adu(
    method: str,
    fixed_value: float = 0.0,
    demand_history: pd.Series = None,
    demand_forecast: pd.Series = None,
    past_horizon_days: int = 30,
    future_horizon_days: int = 30,
    past_weight: float = 0.5,
    future_weight: float = 0.5,
) -> float:
    """
    Dispatcher: computes ADU based on selected method.

    method: "fixed" | "past" | "future" | "blended"
    """
    if demand_history is None:
        demand_history = pd.Series(dtype=float)
    if demand_forecast is None:
        demand_forecast = pd.Series(dtype=float)

    if method == "fixed":
        return adu_fixed(fixed_value)
    elif method == "past":
        return adu_past(demand_history, past_horizon_days)
    elif method == "future":
        return adu_future(demand_forecast, future_horizon_days)
    elif method == "blended":
        past = adu_past(demand_history, past_horizon_days)
        future = adu_future(demand_forecast, future_horizon_days)
        return adu_blended(past, future, past_weight, future_weight)
    else:
        raise ValueError(f"Unknown ADU method: {method!r}. Use fixed/past/future/blended.")
