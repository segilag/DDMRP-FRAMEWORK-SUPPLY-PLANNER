"""
Dynamic Adjustment Factors — extracted from ddmrp_adjustment module.

DDMRP allows planners to apply time-scoped multipliers to any buffer parameter.
This is how the system handles seasonality, promotions, known supply disruptions,
or any planned deviation from the statistical baseline.

Five adjustment types (all multiplicative, date-range scoped):
  DAF   — Demand Adjustment Factor      → multiplies ADU
  LTAF  — Lead Time Adjustment Factor   → multiplies DLT
  RZAF  — Red Zone Adjustment Factor    → multiplies red_zone
  YZAF  — Yellow Zone Adjustment Factor → multiplies yellow_zone
  GZAF  — Green Zone Adjustment Factor  → multiplies green_zone

Additionally, DAF on a parent buffer explodes through the BOM and adds
extra demand (additive, not multiplicative) to child buffers as P.DAF.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from functools import reduce
from operator import mul
from typing import Optional


@dataclass
class AdjustmentFactor:
    """A single time-scoped multiplier applied to a buffer parameter."""
    adjustment_type: str          # "DAF" | "LTAF" | "RZAF" | "YZAF" | "GZAF"
    value: float                  # multiplier (e.g. 1.5 = +50%)
    date_start: date
    date_end: date
    buffer_id: Optional[str] = None


@dataclass
class ParentDemand:
    """Extra demand propagated from a parent buffer's DAF via BOM explosion."""
    buffer_origin_id: str
    extra_demand: float           # additional units/day to add to ADU
    date_start: date
    date_end: date


def _active_factors(
    factors: list[AdjustmentFactor],
    adjustment_type: str,
    today: date,
) -> list[float]:
    """Return values of all active factors of a given type for today."""
    return [
        f.value
        for f in factors
        if f.adjustment_type == adjustment_type
        and f.date_start <= today <= f.date_end
    ]


def _multiply_factors(values: list[float]) -> float:
    """Combine multiple adjustment values multiplicatively. Returns 1.0 if empty."""
    if not values:
        return 1.0
    return reduce(mul, values, 1.0)


def apply_daf(
    adu: float,
    factors: list[AdjustmentFactor],
    today: date,
) -> tuple[float, float]:
    """
    Apply Demand Adjustment Factor to ADU.

    Multiple DAF values multiply together:
        daf_applied = DAF1 × DAF2 × ...
        adu_adjusted = adu × daf_applied

    Returns (adu_adjusted, daf_applied_multiplier).
    """
    values = _active_factors(factors, "DAF", today)
    daf_applied = _multiply_factors(values)
    return adu * daf_applied, daf_applied


def apply_parent_daf(
    adu: float,
    parent_demands: list[ParentDemand],
    today: date,
) -> float:
    """
    Apply Parent DAF — extra demand from upstream buffer adjustments.

    Unlike direct DAF (multiplicative), parent DAF is ADDITIVE:
        adu_adjusted = adu + Σ(active extra_demands)

    This reflects propagated demand from a parent item's seasonal spike
    flowing down through the BOM to components.
    """
    extra = sum(
        pd.extra_demand
        for pd in parent_demands
        if pd.date_start <= today <= pd.date_end
    )
    return adu + extra


def apply_ltaf(
    dlt: float,
    factors: list[AdjustmentFactor],
    today: date,
) -> float:
    """
    Apply Lead Time Adjustment Factor to DLT.

    Use case: known supplier delays, customs periods, holiday shutdowns.
    dlt_adjusted = dlt × LTAF1 × LTAF2 × ...
    """
    values = _active_factors(factors, "LTAF", today)
    return dlt * _multiply_factors(values)


def apply_rzaf(
    red_zone: float,
    factors: list[AdjustmentFactor],
    today: date,
) -> float:
    """
    Apply Red Zone Adjustment Factor.

    Use case: increase safety stock before a long weekend, port strike, etc.
    red_zone_adjusted = red_zone × RZAF1 × RZAF2 × ...
    """
    values = _active_factors(factors, "RZAF", today)
    return red_zone * _multiply_factors(values)


def apply_yzaf(
    yellow_zone: float,
    factors: list[AdjustmentFactor],
    today: date,
) -> tuple[float, float]:
    """
    Apply Yellow Zone Adjustment Factor.

    Returns (yellow_zone_adjusted, top_of_yellow_adjusted).
    Caller must pass top_of_red to recompute top_of_yellow.
    """
    values = _active_factors(factors, "YZAF", today)
    return yellow_zone * _multiply_factors(values)


def apply_gzaf(
    green_zone: float,
    factors: list[AdjustmentFactor],
    today: date,
) -> float:
    """Apply Green Zone Adjustment Factor."""
    values = _active_factors(factors, "GZAF", today)
    return green_zone * _multiply_factors(values)


def apply_all_adjustments(
    adu: float,
    dlt: float,
    red_zone: float,
    yellow_zone: float,
    green_zone: float,
    factors: list[AdjustmentFactor],
    parent_demands: list[ParentDemand],
    today: date,
) -> dict:
    """
    Apply all active adjustment factors and recompute thresholds.

    Returns a dict with all adjusted values and updated thresholds.
    """
    adu_adj, daf_mult = apply_daf(adu, factors, today)
    adu_adj = apply_parent_daf(adu_adj, parent_demands, today)
    dlt_adj = apply_ltaf(dlt, factors, today)
    red_adj = apply_rzaf(red_zone, factors, today)
    yellow_adj = apply_yzaf(yellow_zone, factors, today)
    green_adj = apply_gzaf(green_zone, factors, today)

    top_of_red = red_adj
    top_of_yellow = red_adj + yellow_adj
    top_of_green = top_of_yellow + green_adj

    return {
        "adu": adu_adj,
        "dlt": dlt_adj,
        "red_zone": red_adj,
        "yellow_zone": yellow_adj,
        "green_zone": green_adj,
        "top_of_red": top_of_red,
        "top_of_yellow": top_of_yellow,
        "top_of_green": top_of_green,
        "daf_multiplier": daf_mult,
    }


def explode_demand_to_components(
    bom_structure: dict,
    parent_buffer_id: str,
    extra_demand_per_day: float,
    date_start: date,
    date_end: date,
    component_lead_times: dict[str, float] = None,
) -> list[ParentDemand]:
    """
    Propagate a DAF-driven demand spike from a parent buffer to its components.

    When a parent item has a DAF applied, the extra demand flows down through
    the BOM to component buffers — shifted earlier by each component's lead time
    so components are ready in time.

    bom_structure: {product_id: {"components": [{"product_id", "qty_per", "buffer_id"}]}}
    component_lead_times: {product_id: days} — shifts date_start earlier per component
    """
    if component_lead_times is None:
        component_lead_times = {}

    parent_bom = bom_structure.get(parent_buffer_id, {})
    components = parent_bom.get("components", [])
    result = []

    for comp in components:
        comp_id = comp["product_id"]
        comp_buffer_id = comp.get("buffer_id")
        if not comp_buffer_id:
            continue

        qty_per = float(comp.get("qty_per", 1.0))
        comp_extra_demand = extra_demand_per_day * qty_per

        # Shift date window earlier by component lead time
        clt = component_lead_times.get(comp_id, 0)
        from datetime import timedelta
        comp_date_start = date_start - timedelta(days=clt)
        comp_date_end = date_end - timedelta(days=clt)

        result.append(ParentDemand(
            buffer_origin_id=parent_buffer_id,
            extra_demand=comp_extra_demand,
            date_start=comp_date_start,
            date_end=comp_date_end,
        ))

    return result
