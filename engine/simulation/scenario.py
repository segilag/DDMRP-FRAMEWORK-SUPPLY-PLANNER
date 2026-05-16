"""
DDMRP Buffer Simulation Engine — weekly projection over N months.

Simulates inventory evolution week by week:
  1. Receive any purchase orders due this week
  2. Consume demand (ADU × 7 days)
  3. Compute NFP against the DDMRP pipeline
  4. If NFP < top_of_yellow → trigger a new purchase order
  5. Record full state for reporting

Key design decisions:
  - Weekly granularity (good balance: 78 periods for 18 months, readable in Excel)
  - NFP = on_hand + open_orders_within_DLT (no forward qualified_demand deduction,
    because in simulation we consume demand explicitly each week)
  - One order at a time per buffer (avoids flooding; reorders when pipeline is low)
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from engine.buffers.buffer import (
    compute_buffer_zones,
    compute_planning_priority,
    compute_execution_priority,
    compute_nfp_percent,
)
from engine.replenishment.constraints import apply_all_constraints


@dataclass
class WeeklyState:
    buffer_id: str
    product_name: str
    week_num: int
    week_date: date
    # Inventory
    on_hand_start: float
    received_this_week: float
    demand_this_week: float
    on_hand_end: float
    # Pipeline
    incoming_dlt_qty: float
    qty_in_progress: float
    # NFP & priorities
    nfp: float
    nfp_pct: float
    planning_priority: str
    execution_priority: str
    # Zone thresholds (static for this buffer)
    top_of_red: float
    top_of_yellow: float
    top_of_green: float
    # Replenishment
    order_placed_qty: float
    order_receipt_date: Optional[date]
    # Risk
    stockout: bool
    coverage_days: float


def simulate_buffer(
    buffer_id: str,
    product_name: str,
    adu: float,
    dlt: float,
    lead_time_factor: float,
    variability_factor: float,
    order_cycle: float,
    moq: float,
    rounding_unit: float,
    on_hand_initial: float,
    incoming_dlt_qty: float,
    replenishment_method: str,
    start_date: date,
    horizon_weeks: int = 78,
    max_order_qty: float = 0.0,
    storage_limit: float = 0.0,
) -> list[WeeklyState]:
    """
    Simulate a single DDMRP buffer over horizon_weeks weeks.

    Returns a list of WeeklyState (one per week).
    """
    zones = compute_buffer_zones(
        dlt=dlt,
        adu=adu,
        lead_time_factor=lead_time_factor,
        variability_factor=variability_factor,
        order_cycle=order_cycle,
        moq=moq,
        replenishment_method=replenishment_method,
    )

    top_of_red = zones.top_of_red
    top_of_yellow = zones.top_of_yellow
    top_of_green = zones.top_of_green

    dlt_weeks = max(1, math.ceil(dlt / 7))
    demand_per_week = adu * 7.0
    on_hand = float(on_hand_initial)

    # pending_orders: list of (receipt_week_index, qty)
    pending_orders: list[tuple[int, float]] = []

    # Model the initial incoming_dlt_qty as arriving at week dlt_weeks
    if incoming_dlt_qty > 0:
        pending_orders.append((dlt_weeks, float(incoming_dlt_qty)))

    states: list[WeeklyState] = []

    for week_idx in range(horizon_weeks):
        week_date = start_date + timedelta(weeks=week_idx)

        on_hand_start = on_hand

        # ── 1. Receive orders due this week ──────────────────────────────
        received = sum(qty for (w, qty) in pending_orders if w == week_idx)
        on_hand += received

        # ── 2. Consume demand ─────────────────────────────────────────────
        demand = demand_per_week
        on_hand_before = on_hand
        on_hand = max(0.0, on_hand - demand)
        stockout = on_hand_before < demand

        # ── 3. Pipeline visibility ────────────────────────────────────────
        # Orders arriving in the next DLT window (after today, within DLT weeks)
        incoming_within_dlt = sum(
            qty for (w, qty) in pending_orders
            if week_idx < w <= week_idx + dlt_weeks
        )
        # All open orders (not yet received)
        qty_in_progress = sum(qty for (w, qty) in pending_orders if w > week_idx)

        # ── 4. NFP calculation ────────────────────────────────────────────
        nfp = on_hand + incoming_within_dlt
        nfp_pct = compute_nfp_percent(nfp, top_of_green)
        planning_priority = compute_planning_priority(nfp, top_of_yellow, top_of_red)
        execution_priority = compute_execution_priority(on_hand, top_of_red)

        # ── 5. Replenishment decision ─────────────────────────────────────
        order_placed_qty = 0.0
        order_receipt_date = None

        if nfp < top_of_yellow:
            raw_qty = top_of_green - nfp - qty_in_progress
            if raw_qty > 0:
                constrained_qty = apply_all_constraints(
                    qty=raw_qty,
                    moq=moq,
                    rounding_unit=rounding_unit if rounding_unit > 0 else 1.0,
                    max_order_qty=max_order_qty,
                    storage_limit=storage_limit,
                    current_qty=on_hand,
                )
                if constrained_qty > 0:
                    receipt_week = week_idx + dlt_weeks
                    order_receipt_date = start_date + timedelta(weeks=receipt_week)
                    pending_orders.append((receipt_week, constrained_qty))
                    order_placed_qty = constrained_qty

        # ── 6. Coverage ───────────────────────────────────────────────────
        coverage_days = (on_hand / adu) if adu > 0 else 999.0

        states.append(WeeklyState(
            buffer_id=buffer_id,
            product_name=product_name,
            week_num=week_idx + 1,
            week_date=week_date,
            on_hand_start=round(on_hand_start, 1),
            received_this_week=round(received, 1),
            demand_this_week=round(demand, 1),
            on_hand_end=round(on_hand, 1),
            incoming_dlt_qty=round(incoming_within_dlt, 1),
            qty_in_progress=round(qty_in_progress, 1),
            nfp=round(nfp, 1),
            nfp_pct=round(nfp_pct, 1),
            planning_priority=planning_priority,
            execution_priority=execution_priority,
            top_of_red=round(top_of_red, 1),
            top_of_yellow=round(top_of_yellow, 1),
            top_of_green=round(top_of_green, 1),
            order_placed_qty=round(order_placed_qty, 1),
            order_receipt_date=order_receipt_date,
            stockout=stockout,
            coverage_days=round(coverage_days, 1),
        ))

    return states


def simulate_all_buffers(
    buffers_df,
    start_date: date,
    horizon_weeks: int = 78,
) -> dict[str, list[WeeklyState]]:
    """
    Run simulation for every buffer in the DataFrame.
    Returns {buffer_id: [WeeklyState, ...]}
    """
    results = {}
    for _, row in buffers_df.iterrows():
        states = simulate_buffer(
            buffer_id=str(row["buffer_id"]),
            product_name=str(row["product_name"]),
            adu=float(row["adu"]),
            dlt=float(row["dlt"]),
            lead_time_factor=float(row["lead_time_factor"]),
            variability_factor=float(row["variability_factor"]),
            order_cycle=float(row["order_cycle"]),
            moq=float(row.get("moq", 0)),
            rounding_unit=float(row.get("rounding_unit", 1)),
            on_hand_initial=float(row["on_hand"]),
            incoming_dlt_qty=float(row.get("incoming_dlt_qty", 0)),
            replenishment_method=str(row.get("replenishment_method", "replenish")),
            start_date=start_date,
            horizon_weeks=horizon_weeks,
            max_order_qty=float(row.get("max_order_qty", 0)),
            storage_limit=float(row.get("storage_limit", 0)),
        )
        results[str(row["buffer_id"])] = states
    return results
