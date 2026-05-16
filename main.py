"""
Supply Planning Framework — End-to-End Demo

Demonstrates the full DDMRP calculation pipeline:
  1. Load buffer data from CSV
  2. Compute buffer zones (red / yellow / green)
  3. Compute Net Flow Position (NFP)
  4. Assign planning & execution priorities
  5. Generate replenishment recommendations
  6. Apply purchasing constraints
  7. Create purchase suggestions
  8. Evaluate risk warnings
  9. Print executive report
"""

import json
import pandas as pd
from datetime import date
from pathlib import Path

from engine.buffers.buffer import compute_buffer_zones
from engine.buffers.nfp import NetFlowEngine
from engine.replenishment.recommender import batch_replenishment
from engine.projections.coverage import add_coverage_days
from engine.purchasing.purchase_suggestion import (
    generate_purchase_suggestions,
    print_purchase_report,
)
from engine.risk.warnings import evaluate_warnings_batch

DATA_DIR = Path(__file__).parent / "data"


def load_buffers(path: Path) -> pd.DataFrame:
    return pd.read_csv(path)


def compute_all_zones(df: pd.DataFrame) -> pd.DataFrame:
    """Add zone columns to the buffer DataFrame."""
    records = []
    for _, row in df.iterrows():
        zones = compute_buffer_zones(
            dlt=row["dlt"],
            adu=row["adu"],
            lead_time_factor=row["lead_time_factor"],
            variability_factor=row["variability_factor"],
            order_cycle=row["order_cycle"],
            moq=row.get("moq", 0.0),
            replenishment_method=row.get("replenishment_method", "replenish"),
        )
        records.append({
            "buffer_id": row["buffer_id"],
            "red_zone": zones.red_zone,
            "yellow_zone": zones.yellow_zone,
            "green_zone": zones.green_zone,
            "top_of_red": zones.top_of_red,
            "top_of_yellow": zones.top_of_yellow,
            "top_of_green": zones.top_of_green,
        })
    zones_df = pd.DataFrame(records)
    return df.merge(zones_df, on="buffer_id")


def print_buffer_status(df: pd.DataFrame) -> None:
    print(f"\n{'='*90}")
    print(f"  DDMRP BUFFER STATUS REPORT — {date.today()}")
    print(f"{'='*90}")
    print(
        f"{'Buffer':<10} {'Product':<22} {'ADU':>6} {'DLT':>5} "
        f"{'TOR':>8} {'TOY':>8} {'TOG':>8} "
        f"{'On Hand':>8} {'NFP':>8} {'NFP%':>7} "
        f"{'Plan':>8} {'Exec':>8}"
    )
    print(f"{'-'*90}")

    priority_icon = {"red": "🔴", "yellow": "🟡", "green": "🟢"}

    for _, r in df.iterrows():
        plan = r.get("planning_priority", "?")
        exec_ = r.get("execution_priority", "?")
        print(
            f"{r['buffer_id']:<10} {r['product_name']:<22} {r['adu']:>6.1f} {r['dlt']:>5.0f} "
            f"{r['top_of_red']:>8.0f} {r['top_of_yellow']:>8.0f} {r['top_of_green']:>8.0f} "
            f"{r['on_hand']:>8.0f} {r['nfp']:>8.0f} {r.get('nfp_pct', 0):>6.1f}% "
            f"{plan.upper():>8} {exec_.upper():>8}"
        )
    print(f"{'='*90}\n")


def print_warnings(warnings: list) -> None:
    if not warnings:
        print("No risk warnings detected.\n")
        return

    print(f"\n{'='*60}")
    print("  RISK WARNINGS")
    print(f"{'='*60}")
    for w in warnings:
        sev = w.severity.upper()
        print(f"[{sev}] {w.buffer_id} — {w.rule_name}")
    print(f"{'='*60}\n")


def main():
    print("\nLoading buffer data...")
    df = load_buffers(DATA_DIR / "sample_buffers.csv")
    print(f"  {len(df)} buffers loaded.")

    print("Computing buffer zones...")
    df = compute_all_zones(df)

    print("Running Net Flow Position engine...")
    engine = NetFlowEngine()
    df = engine.run(df)

    print("Computing coverage days...")
    df = add_coverage_days(df)

    print_buffer_status(df)

    print("Generating replenishment recommendations...")
    replenish_df = batch_replenishment(df)
    print(f"  {len(replenish_df)} buffers need replenishment.")

    suggestions = generate_purchase_suggestions(replenish_df, today=date.today())
    print_purchase_report(suggestions)

    print("Evaluating risk warnings...")
    buffer_records = df.to_dict(orient="records")
    warnings = evaluate_warnings_batch(buffer_records)
    print_warnings(warnings)

    print("Done. Framework is operational.")


if __name__ == "__main__":
    main()
