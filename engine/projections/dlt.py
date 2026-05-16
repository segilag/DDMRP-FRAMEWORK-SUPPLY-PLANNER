"""
Decoupled Lead Time (DLT) — critical path through the supply chain.

DLT is the longest unprotected lead time a buffer must cover.
It stops at any upstream item that already has a buffer (a decoupling point),
because that item will independently manage its own replenishment.

Extracted from mrp_bom.py (_get_longest_path / _get_produce_delay).
"""

from __future__ import annotations
from typing import Optional


def compute_dlt(
    product_id: str,
    item_type: str,
    supplier_lead_times: dict[str, float],
    bom_structure: dict[str, dict],
    buffered_products: set[str],
    production_delays: dict[str, float] = None,
    visited: set[str] = None,
) -> float:
    """
    Recursively compute the Decoupled Lead Time for a product.

    Parameters
    ----------
    product_id:         product being evaluated
    item_type:          "purchased" | "manufactured" | "distributed"
    supplier_lead_times: {product_id: days} for purchased items
    bom_structure:      {product_id: {"production_delay": float,
                                      "components": [
                                          {"product_id": str,
                                           "item_type": str,
                                           "qty_per": float}
                                      ]}}
    buffered_products:  set of product_ids that have their own DDMRP buffer
                        — these are decoupling points, DLT contribution = 0
    production_delays:  {product_id: days} manufacturing time (fallback if not in BOM)
    visited:            internal cycle guard

    Returns
    -------
    float: DLT in calendar days
    """
    if production_delays is None:
        production_delays = {}
    if visited is None:
        visited = set()

    # Decoupling point: upstream buffer absorbs variability, DLT contribution = 0
    if product_id in buffered_products:
        return 0.0

    # Cycle guard (circular BOMs)
    if product_id in visited:
        return 0.0
    visited = visited | {product_id}

    if item_type == "purchased":
        return float(supplier_lead_times.get(product_id, 0.0))

    if item_type == "distributed":
        # For distributed items, lead time is supplied externally
        return float(supplier_lead_times.get(product_id, 0.0))

    if item_type == "manufactured":
        bom = bom_structure.get(product_id)
        if not bom:
            return float(production_delays.get(product_id, 0.0))

        production_delay = float(bom.get("production_delay", 0.0))
        components = bom.get("components", [])

        if not components:
            return production_delay

        # Critical path: longest path through all BOM branches
        longest_component_path = max(
            compute_dlt(
                product_id=comp["product_id"],
                item_type=comp.get("item_type", "purchased"),
                supplier_lead_times=supplier_lead_times,
                bom_structure=bom_structure,
                buffered_products=buffered_products,
                production_delays=production_delays,
                visited=visited,
            )
            for comp in components
        )
        return production_delay + longest_component_path

    return 0.0


def compute_dlt_batch(
    products: list[dict],
    supplier_lead_times: dict[str, float],
    bom_structure: dict[str, dict],
    buffered_products: set[str],
    production_delays: dict[str, float] = None,
) -> dict[str, float]:
    """
    Compute DLT for a list of products.

    Each item in products must have: {"product_id": str, "item_type": str}
    Returns {product_id: dlt_days}.
    """
    return {
        p["product_id"]: compute_dlt(
            product_id=p["product_id"],
            item_type=p.get("item_type", "purchased"),
            supplier_lead_times=supplier_lead_times,
            bom_structure=bom_structure,
            buffered_products=buffered_products,
            production_delays=production_delays or {},
        )
        for p in products
    }
