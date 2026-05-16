"""
Purchase Suggestion Generator — extracted from make_procurement_buffer.py.

Transforms replenishment recommendations into structured purchase suggestions
ready for buyer review or direct ERP import.

Each suggestion captures:
  - what to buy (product, qty, UOM)
  - from whom (supplier)
  - when (suggested order date based on DLT)
  - why (planning priority + NFP context)
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional
import pandas as pd


@dataclass
class PurchaseSuggestion:
    buffer_id: str
    product_id: str
    product_name: str
    supplier_id: str
    supplier_name: str
    qty: float
    uom: str
    suggested_order_date: date
    expected_receipt_date: date
    planning_priority: str       # "red" | "yellow" | "green"
    execution_priority: str
    nfp: float
    nfp_pct: float
    on_hand: float
    top_of_green: float
    notes: str = ""


def generate_purchase_suggestions(
    replenishment_df: pd.DataFrame,
    today: date = None,
    default_supplier_id: str = "UNKNOWN",
    default_supplier_name: str = "Unknown Supplier",
    default_uom: str = "units",
) -> list[PurchaseSuggestion]:
    """
    Convert a replenishment DataFrame into PurchaseSuggestion objects.

    replenishment_df: output of batch_replenishment() with at least:
      buffer_id, product_id, recommended_qty, nfp, nfp_pct,
      top_of_green, on_hand, planning_priority, execution_priority, dlt

    Optional columns (will use defaults if missing):
      product_name, supplier_id, supplier_name, uom
    """
    if today is None:
        today = date.today()

    suggestions = []

    for _, row in replenishment_df.iterrows():
        dlt = float(row.get("dlt", 0))
        expected_receipt = today + timedelta(days=dlt)

        suggestion = PurchaseSuggestion(
            buffer_id=str(row.get("buffer_id", "")),
            product_id=str(row.get("product_id", "")),
            product_name=str(row.get("product_name", row.get("product_id", ""))),
            supplier_id=str(row.get("supplier_id", default_supplier_id)),
            supplier_name=str(row.get("supplier_name", default_supplier_name)),
            qty=float(row.get("recommended_qty", 0)),
            uom=str(row.get("uom", default_uom)),
            suggested_order_date=today,
            expected_receipt_date=expected_receipt,
            planning_priority=str(row.get("planning_priority", "yellow")),
            execution_priority=str(row.get("execution_priority", "yellow")),
            nfp=float(row.get("nfp", 0)),
            nfp_pct=float(row.get("nfp_pct", 0)),
            on_hand=float(row.get("on_hand", 0)),
            top_of_green=float(row.get("top_of_green", 0)),
        )
        suggestions.append(suggestion)

    # Sort by urgency: red first, then yellow, then green
    priority_order = {"red": 0, "yellow": 1, "green": 2}
    suggestions.sort(key=lambda s: priority_order.get(s.planning_priority, 9))
    return suggestions


def suggestions_to_dataframe(suggestions: list[PurchaseSuggestion]) -> pd.DataFrame:
    """Convert list of PurchaseSuggestion to a flat DataFrame for export or display."""
    return pd.DataFrame([vars(s) for s in suggestions])


def print_purchase_report(suggestions: list[PurchaseSuggestion]) -> None:
    """Print a human-readable purchase suggestion report."""
    if not suggestions:
        print("No replenishment needed.")
        return

    print(f"\n{'='*70}")
    print(f"  PURCHASE SUGGESTIONS — {date.today()}")
    print(f"{'='*70}")
    print(f"{'Priority':<10} {'Product':<20} {'Supplier':<18} {'Qty':>8} {'UOM':<8} {'Receipt Date'}")
    print(f"{'-'*70}")

    for s in suggestions:
        priority_label = s.planning_priority.upper()
        print(
            f"{priority_label:<10} {s.product_name:<20} {s.supplier_name:<18} "
            f"{s.qty:>8.1f} {s.uom:<8} {s.expected_receipt_date}"
        )

    print(f"{'='*70}")
    print(f"Total suggestions: {len(suggestions)}")
    total_red = sum(1 for s in suggestions if s.planning_priority == "red")
    total_yellow = sum(1 for s in suggestions if s.planning_priority == "yellow")
    print(f"  RED (urgent): {total_red}  |  YELLOW (planned): {total_yellow}")
    print()
