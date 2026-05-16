"""
Replenishment constraints — quantity enforcement rules.

Extracted from make_procurement_buffer.py and stock_buffer_capacity_limit.

These functions ensure that recommended quantities respect real-world
purchasing and storage constraints before generating purchase orders.
"""

import math


def apply_moq_constraint(qty: float, moq: float) -> float:
    """
    Enforce minimum order quantity.

    If the recommended qty is less than MOQ, lift it to MOQ.
    If qty is already 0 (no replenishment needed), keep it 0.
    """
    if qty <= 0:
        return 0.0
    return max(qty, moq) if moq > 0 else qty


def apply_rounding(qty: float, rounding_unit: float) -> float:
    """
    Round qty up to the nearest multiple of rounding_unit.

    Suppliers often require orders in pallet multiples, case packs, etc.
    Always rounds UP to avoid under-ordering.
    """
    if rounding_unit <= 0:
        return qty
    return math.ceil(qty / rounding_unit) * rounding_unit


def apply_max_order_qty(qty: float, max_order_qty: float) -> float:
    """
    Cap at maximum order quantity (supplier constraint or warehouse throughput).
    """
    if max_order_qty <= 0:
        return qty
    return min(qty, max_order_qty)


def apply_capacity_constraint(
    recommended_qty: float,
    storage_limit: float,
    current_qty: float,
    incoming_short_term_qty: float = 0.0,
) -> float:
    """
    Prevent over-ordering when storage capacity is limited.

    Available storage = storage_limit - current_qty - incoming_short_term_qty
    Caps recommended_qty at available_storage.

    Extracted from stock_buffer_capacity_limit module.
    """
    if storage_limit <= 0:
        return recommended_qty
    available_storage = storage_limit - current_qty - incoming_short_term_qty
    return max(0.0, min(recommended_qty, available_storage))


def apply_all_constraints(
    qty: float,
    moq: float = 0.0,
    rounding_unit: float = 1.0,
    max_order_qty: float = 0.0,
    storage_limit: float = 0.0,
    current_qty: float = 0.0,
    incoming_short_term_qty: float = 0.0,
) -> float:
    """
    Apply all constraints in the correct sequence:
    1. Capacity constraint (can't fit more than storage allows)
    2. MOQ (must order at least the minimum)
    3. Max order qty (supplier cap)
    4. Rounding (to pallet/case/unit multiple)
    """
    qty = apply_capacity_constraint(qty, storage_limit, current_qty, incoming_short_term_qty)
    qty = apply_moq_constraint(qty, moq)
    qty = apply_max_order_qty(qty, max_order_qty)
    qty = apply_rounding(qty, rounding_unit)
    return qty
