"""
Proyección de Compras 18 Meses — Export a Excel

Genera un archivo Excel con 6 hojas:

  1. Resumen Ejecutivo     — KPIs de cada buffer para los 18 meses
  2. Inventario Semanal   — Mapa de on_hand por semana y buffer (color rojo/amarillo/verde)
  3. NFP Semanal          — Net Flow Position % por semana y buffer
  4. Órdenes de Compra    — Todas las órdenes generadas en el horizonte
  5. Detalle por Buffer   — Semana a semana completo para análisis
  6. Alertas de Riesgo    — Semanas con stockout o zona roja
"""

from __future__ import annotations
import math
from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import (
    PatternFill, Font, Alignment, Border, Side, numbers
)
from openpyxl.utils import get_column_letter
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.formatting.rule import ColorScaleRule, CellIsRule, FormulaRule

BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "data"

# ── Colors ────────────────────────────────────────────────────────────────────
RED    = "FFB3B3"
YELLOW = "FFF2CC"
GREEN  = "C6EFCE"
DARK_RED    = "FF0000"
DARK_YELLOW = "FF9900"
DARK_GREEN  = "00B050"
HEADER_BG   = "1F4E79"
HEADER_FG   = "FFFFFF"
SUBHEADER   = "2E75B6"
STRIPE      = "EBF3FB"
WHITE       = "FFFFFF"
ORANGE      = "FCE4D6"

# ── Style helpers ─────────────────────────────────────────────────────────────

def fill(hex_color: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_color)

def header_font(bold=True, color=HEADER_FG, size=10) -> Font:
    return Font(name="Calibri", bold=bold, color=color, size=size)

def cell_font(bold=False, color="000000", size=9) -> Font:
    return Font(name="Calibri", bold=bold, color=color, size=size)

def center() -> Alignment:
    return Alignment(horizontal="center", vertical="center", wrap_text=True)

def left() -> Alignment:
    return Alignment(horizontal="left", vertical="center")

def thin_border() -> Border:
    s = Side(style="thin", color="CCCCCC")
    return Border(left=s, right=s, top=s, bottom=s)

def priority_fill(priority: str) -> PatternFill:
    return fill({"red": RED, "yellow": YELLOW, "green": GREEN}.get(priority, WHITE))

def priority_font(priority: str) -> Font:
    color = {"red": DARK_RED, "yellow": "7D6608", "green": "1D6A28"}.get(priority, "000000")
    return Font(name="Calibri", bold=True, color=color, size=9)


def style_header_row(ws, row, col_start=1, col_end=None, bg=HEADER_BG):
    """Apply header style to a row."""
    max_col = col_end or ws.max_column
    for c in range(col_start, max_col + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = fill(bg)
        cell.font = header_font()
        cell.alignment = center()
        cell.border = thin_border()


def auto_width(ws, min_width=8, max_width=40):
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            try:
                max_len = max(max_len, len(str(cell.value or "")))
            except Exception:
                pass
        ws.column_dimensions[col_letter].width = max(min_width, min(max_width, max_len + 2))


# ── Sheet builders ─────────────────────────────────────────────────────────────

def build_resumen(wb: Workbook, all_states: dict, buffers_df: pd.DataFrame):
    ws = wb.create_sheet("📊 Resumen Ejecutivo")
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A3"

    # Title
    ws.merge_cells("A1:O1")
    title = ws["A1"]
    title.value = f"PROYECCIÓN DE COMPRAS — DDMRP — 18 MESES"
    title.fill = fill(HEADER_BG)
    title.font = Font(name="Calibri", bold=True, color=HEADER_FG, size=14)
    title.alignment = center()
    ws.row_dimensions[1].height = 30

    headers = [
        "Buffer ID", "Producto", "ADU\n(u/día)", "DLT\n(días)",
        "TOR", "TOY", "TOG",
        "Inv. Inicial", "Inv. Final",
        "Semanas\nRoja", "Semanas\nAmarilla", "Semanas\nVerde",
        "Stockouts\n(sem)", "Total Órdenes\n(#)", "Total Qty\nOrdenada",
    ]
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=2, column=c, value=h)
        cell.fill = fill(SUBHEADER)
        cell.font = header_font(size=9)
        cell.alignment = center()
        cell.border = thin_border()
    ws.row_dimensions[2].height = 36

    buf_map = buffers_df.set_index("buffer_id").to_dict(orient="index")

    for r, (buf_id, states) in enumerate(all_states.items(), 3):
        meta = buf_map.get(buf_id, {})
        s0 = states[0]
        s_last = states[-1]

        weeks_red    = sum(1 for s in states if s.planning_priority == "red")
        weeks_yellow = sum(1 for s in states if s.planning_priority == "yellow")
        weeks_green  = sum(1 for s in states if s.planning_priority == "green")
        stockout_weeks = sum(1 for s in states if s.stockout)
        orders_placed  = [s for s in states if s.order_placed_qty > 0]
        total_qty = sum(s.order_placed_qty for s in orders_placed)

        row_data = [
            buf_id,
            meta.get("product_name", ""),
            meta.get("adu", ""),
            meta.get("dlt", ""),
            s0.top_of_red,
            s0.top_of_yellow,
            s0.top_of_green,
            s0.on_hand_start,
            s_last.on_hand_end,
            weeks_red,
            weeks_yellow,
            weeks_green,
            stockout_weeks,
            len(orders_placed),
            round(total_qty, 0),
        ]

        bg = STRIPE if r % 2 == 0 else WHITE
        for c, val in enumerate(row_data, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.fill = fill(bg)
            cell.font = cell_font(size=9)
            cell.alignment = center() if c > 2 else left()
            cell.border = thin_border()

        # Color semanas rojas/amarillas/verdes
        ws.cell(row=r, column=10).fill = fill(RED)
        ws.cell(row=r, column=10).font = priority_font("red")
        ws.cell(row=r, column=11).fill = fill(YELLOW)
        ws.cell(row=r, column=11).font = priority_font("yellow")
        ws.cell(row=r, column=12).fill = fill(GREEN)
        ws.cell(row=r, column=12).font = priority_font("green")
        if stockout_weeks > 0:
            ws.cell(row=r, column=13).fill = fill(RED)
            ws.cell(row=r, column=13).font = priority_font("red")

    auto_width(ws, min_width=10)
    ws.column_dimensions["B"].width = 24


def build_inventario_mapa(wb: Workbook, all_states: dict):
    ws = wb.create_sheet("📦 Inventario Semanal")
    ws.sheet_view.showGridLines = False

    # Build a dict of {buffer_id: {week_num: state}}
    buf_list = list(all_states.keys())
    n_weeks = len(next(iter(all_states.values())))

    ws.merge_cells(f"A1:{get_column_letter(n_weeks + 3)}1")
    ws["A1"].value = "INVENTARIO ON-HAND POR SEMANA (unidades) — zona de color = prioridad de planificación"
    ws["A1"].fill = fill(HEADER_BG)
    ws["A1"].font = header_font(size=12)
    ws["A1"].alignment = center()
    ws.row_dimensions[1].height = 24

    # Header row: weeks
    ws.cell(row=2, column=1, value="Buffer ID").fill = fill(SUBHEADER)
    ws.cell(row=2, column=2, value="Producto").fill = fill(SUBHEADER)
    ws.cell(row=2, column=3, value="ADU").fill = fill(SUBHEADER)
    for c in range(1, 4):
        ws.cell(row=2, column=c).font = header_font(size=9)
        ws.cell(row=2, column=c).alignment = center()

    sample_states = next(iter(all_states.values()))
    for w, state in enumerate(sample_states, 4):
        cell = ws.cell(row=2, column=w)
        cell.value = state.week_date.strftime("S%U\n%b%y") if w % 4 == 0 else state.week_date.strftime("S%U")
        cell.fill = fill(SUBHEADER)
        cell.font = header_font(size=8)
        cell.alignment = center()
    ws.row_dimensions[2].height = 28

    for r, (buf_id, states) in enumerate(all_states.items(), 3):
        bg = STRIPE if r % 2 == 0 else WHITE
        ws.cell(row=r, column=1, value=buf_id).fill = fill(bg)
        ws.cell(row=r, column=2, value=states[0].product_name).fill = fill(bg)
        ws.cell(row=r, column=3, value=round(states[0].demand_this_week / 7, 1)).fill = fill(bg)
        for c in range(1, 4):
            ws.cell(row=r, column=c).font = cell_font(size=9)
            ws.cell(row=r, column=c).alignment = center()
        for w, state in enumerate(states, 4):
            cell = ws.cell(row=r, column=w)
            cell.value = state.on_hand_end
            cell.fill = priority_fill(state.planning_priority)
            cell.font = priority_font(state.planning_priority)
            cell.alignment = center()
            cell.number_format = "#,##0"
        ws.row_dimensions[r].height = 18

    ws.freeze_panes = "D3"
    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 6
    for c in range(4, n_weeks + 4):
        ws.column_dimensions[get_column_letter(c)].width = 7


def build_nfp_mapa(wb: Workbook, all_states: dict):
    ws = wb.create_sheet("🎯 NFP% Semanal")
    ws.sheet_view.showGridLines = False

    n_weeks = len(next(iter(all_states.values())))

    ws.merge_cells(f"A1:{get_column_letter(n_weeks + 3)}1")
    ws["A1"].value = "NET FLOW POSITION % (NFP/TOG × 100) — rojo <50% | amarillo 50–100% | verde >100%"
    ws["A1"].fill = fill(HEADER_BG)
    ws["A1"].font = header_font(size=12)
    ws["A1"].alignment = center()
    ws.row_dimensions[1].height = 24

    ws.cell(row=2, column=1, value="Buffer ID").fill = fill(SUBHEADER)
    ws.cell(row=2, column=2, value="Producto").fill = fill(SUBHEADER)
    ws.cell(row=2, column=3, value="TOG").fill = fill(SUBHEADER)
    for c in range(1, 4):
        ws.cell(row=2, column=c).font = header_font(size=9)
        ws.cell(row=2, column=c).alignment = center()

    sample_states = next(iter(all_states.values()))
    for w, state in enumerate(sample_states, 4):
        cell = ws.cell(row=2, column=w)
        cell.value = state.week_date.strftime("S%U\n%b%y") if w % 4 == 0 else state.week_date.strftime("S%U")
        cell.fill = fill(SUBHEADER)
        cell.font = header_font(size=8)
        cell.alignment = center()
    ws.row_dimensions[2].height = 28

    for r, (buf_id, states) in enumerate(all_states.items(), 3):
        bg = STRIPE if r % 2 == 0 else WHITE
        ws.cell(row=r, column=1, value=buf_id).fill = fill(bg)
        ws.cell(row=r, column=2, value=states[0].product_name).fill = fill(bg)
        ws.cell(row=r, column=3, value=states[0].top_of_green).fill = fill(bg)
        for c in range(1, 4):
            ws.cell(row=r, column=c).font = cell_font(size=9)
            ws.cell(row=r, column=c).alignment = center()
        for w, state in enumerate(states, 4):
            cell = ws.cell(row=r, column=w)
            pct = state.nfp_pct
            cell.value = round(pct, 0)
            cell.fill = priority_fill(state.planning_priority)
            cell.font = priority_font(state.planning_priority)
            cell.alignment = center()
            cell.number_format = '0"%"'
        ws.row_dimensions[r].height = 18

    ws.freeze_panes = "D3"
    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 8
    for c in range(4, n_weeks + 4):
        ws.column_dimensions[get_column_letter(c)].width = 7


def build_ordenes(wb: Workbook, all_states: dict, buffers_df: pd.DataFrame):
    ws = wb.create_sheet("🛒 Órdenes de Compra")
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A3"

    ws.merge_cells("A1:I1")
    ws["A1"].value = "PLAN DE ÓRDENES DE COMPRA — 18 MESES"
    ws["A1"].fill = fill(HEADER_BG)
    ws["A1"].font = header_font(size=13)
    ws["A1"].alignment = center()
    ws.row_dimensions[1].height = 28

    headers = [
        "Buffer ID", "Producto", "Proveedor",
        "Fecha Orden", "Semana\nOrden", "Fecha Recepción", "Semana\nRecepción",
        "Cantidad", "UOM",
    ]
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=2, column=c, value=h)
        cell.fill = fill(SUBHEADER)
        cell.font = header_font(size=9)
        cell.alignment = center()
        cell.border = thin_border()
    ws.row_dimensions[2].height = 32

    buf_map = buffers_df.set_index("buffer_id").to_dict(orient="index")
    rows = []
    for buf_id, states in all_states.items():
        meta = buf_map.get(buf_id, {})
        for state in states:
            if state.order_placed_qty > 0:
                rows.append({
                    "buf_id": buf_id,
                    "product_name": state.product_name,
                    "supplier": meta.get("supplier_name", "—"),
                    "order_date": state.week_date,
                    "order_week": state.week_num,
                    "receipt_date": state.order_receipt_date,
                    "receipt_week": state.week_num + max(1, math.ceil(float(meta.get("dlt", 7)) / 7)),
                    "qty": state.order_placed_qty,
                    "uom": meta.get("uom", "units"),
                })

    rows.sort(key=lambda x: x["order_date"])

    for r_idx, row in enumerate(rows, 3):
        bg = STRIPE if r_idx % 2 == 0 else WHITE
        vals = [
            row["buf_id"], row["product_name"], row["supplier"],
            row["order_date"], row["order_week"],
            row["receipt_date"], row["receipt_week"],
            row["qty"], row["uom"],
        ]
        for c, val in enumerate(vals, 1):
            cell = ws.cell(row=r_idx, column=c, value=val)
            cell.fill = fill(bg)
            cell.font = cell_font(size=9)
            cell.alignment = center()
            cell.border = thin_border()
            if c in (4, 6) and isinstance(val, date):
                cell.number_format = "DD/MM/YYYY"

        ws.row_dimensions[r_idx].height = 16

    # Totals row
    last = len(rows) + 3
    ws.cell(row=last, column=1, value="TOTAL").fill = fill(SUBHEADER)
    ws.cell(row=last, column=1).font = header_font()
    total_qty = sum(r["qty"] for r in rows)
    ws.cell(row=last, column=8, value=total_qty).fill = fill(SUBHEADER)
    ws.cell(row=last, column=8).font = header_font()
    ws.cell(row=last, column=8).number_format = "#,##0"
    ws.cell(row=last, column=7, value=f"{len(rows)} órdenes").fill = fill(SUBHEADER)
    ws.cell(row=last, column=7).font = header_font()

    auto_width(ws, min_width=10, max_width=35)


def build_detalle(wb: Workbook, all_states: dict):
    ws = wb.create_sheet("📋 Detalle por Buffer")
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A3"

    ws.merge_cells("A1:P1")
    ws["A1"].value = "DETALLE SEMANA A SEMANA — TODOS LOS BUFFERS"
    ws["A1"].fill = fill(HEADER_BG)
    ws["A1"].font = header_font(size=12)
    ws["A1"].alignment = center()
    ws.row_dimensions[1].height = 24

    headers = [
        "Buffer", "Producto", "Semana", "Fecha",
        "Inv Inicio", "Recibido", "Demanda", "Inv Final",
        "Pipeline\n(en tránsito)", "NFP", "NFP%",
        "TOR", "TOY", "TOG",
        "Prioridad\nPlan", "Orden\nColocada", "Fecha\nRecepción",
        "Cobertura\n(días)", "Stockout",
    ]
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=2, column=c, value=h)
        cell.fill = fill(SUBHEADER)
        cell.font = header_font(size=8)
        cell.alignment = center()
        cell.border = thin_border()
    ws.row_dimensions[2].height = 34

    r = 3
    for buf_id, states in all_states.items():
        for state in states:
            bg = STRIPE if r % 2 == 0 else WHITE
            row_data = [
                state.buffer_id, state.product_name, state.week_num, state.week_date,
                state.on_hand_start, state.received_this_week, state.demand_this_week, state.on_hand_end,
                state.qty_in_progress, state.nfp, state.nfp_pct,
                state.top_of_red, state.top_of_yellow, state.top_of_green,
                state.planning_priority.upper(),
                state.order_placed_qty if state.order_placed_qty > 0 else "",
                state.order_receipt_date or "",
                state.coverage_days,
                "⚠ SÍ" if state.stockout else "",
            ]
            for c, val in enumerate(row_data, 1):
                cell = ws.cell(row=r, column=c, value=val)
                cell.fill = fill(bg)
                cell.font = cell_font(size=8)
                cell.alignment = center()
                cell.border = thin_border()
                if c == 4 and isinstance(val, date):
                    cell.number_format = "DD/MM/YY"
                if c == 17 and isinstance(val, date):
                    cell.number_format = "DD/MM/YY"

            # Color priority cell
            prio_cell = ws.cell(row=r, column=15)
            prio_cell.fill = priority_fill(state.planning_priority)
            prio_cell.font = priority_font(state.planning_priority)

            if state.stockout:
                ws.cell(row=r, column=19).fill = fill(RED)
                ws.cell(row=r, column=19).font = priority_font("red")

            ws.row_dimensions[r].height = 14
            r += 1

    auto_width(ws, min_width=8, max_width=20)
    ws.column_dimensions["B"].width = 22


def build_alertas(wb: Workbook, all_states: dict):
    ws = wb.create_sheet("🚨 Alertas de Riesgo")
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A3"

    ws.merge_cells("A1:H1")
    ws["A1"].value = "ALERTAS DE RIESGO — SEMANAS CRÍTICAS"
    ws["A1"].fill = fill("C00000")
    ws["A1"].font = header_font(size=13)
    ws["A1"].alignment = center()
    ws.row_dimensions[1].height = 28

    headers = ["Buffer", "Producto", "Semana", "Fecha", "Tipo Alerta", "On Hand", "NFP%", "Prioridad"]
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=2, column=c, value=h)
        cell.fill = fill(SUBHEADER)
        cell.font = header_font(size=9)
        cell.alignment = center()
        cell.border = thin_border()
    ws.row_dimensions[2].height = 24

    r = 3
    for buf_id, states in all_states.items():
        for state in states:
            alerts = []
            if state.stockout:
                alerts.append("🔴 STOCKOUT FÍSICO")
            if state.nfp < 0:
                alerts.append("🔴 NFP NEGATIVO")
            if state.on_hand_end < state.top_of_red * 0.5:
                alerts.append("🔴 Inv < 50% TOR")
            if state.planning_priority == "red" and not state.stockout and state.nfp >= 0:
                alerts.append("🟡 Zona Roja NFP")
            if state.on_hand_end > state.top_of_green * 1.5:
                alerts.append("🔵 Exceso stock")

            for alert in alerts:
                row_data = [
                    state.buffer_id, state.product_name,
                    state.week_num, state.week_date,
                    alert,
                    round(state.on_hand_end, 0),
                    f"{state.nfp_pct:.0f}%",
                    state.planning_priority.upper(),
                ]
                severity_color = RED if "🔴" in alert else (YELLOW if "🟡" in alert else STRIPE)
                for c, val in enumerate(row_data, 1):
                    cell = ws.cell(row=r, column=c, value=val)
                    cell.fill = fill(severity_color)
                    cell.font = cell_font(size=9, bold="🔴" in alert)
                    cell.alignment = center()
                    cell.border = thin_border()
                    if c == 4 and isinstance(val, date):
                        cell.number_format = "DD/MM/YYYY"
                ws.row_dimensions[r].height = 16
                r += 1

    auto_width(ws, min_width=10, max_width=35)
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["E"].width = 24


# ── Main export ───────────────────────────────────────────────────────────────

def export_to_excel(all_states: dict, buffers_df: pd.DataFrame, output_path: Path):
    wb = Workbook()
    wb.remove(wb.active)  # remove default sheet

    print("  [1/6] Resumen Ejecutivo")
    build_resumen(wb, all_states, buffers_df)

    print("  [2/6] Inventario Semanal (mapa de calor)")
    build_inventario_mapa(wb, all_states)

    print("  [3/6] NFP% Semanal (mapa de calor)")
    build_nfp_mapa(wb, all_states)

    print("  [4/6] Ordenes de Compra")
    build_ordenes(wb, all_states, buffers_df)

    print("  [5/6] Detalle por Buffer")
    build_detalle(wb, all_states)

    print("  [6/6] Alertas de Riesgo")
    build_alertas(wb, all_states)

    wb.save(output_path)
    print(f"\n  OK - Excel guardado en: {output_path}")


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(BASE_DIR))

    from engine.simulation.scenario import simulate_all_buffers

    print("\n" + "="*60)
    print("  PROYECCION DE COMPRAS 18 MESES - DDMRP")
    print("="*60)

    print("\nCargando datos de buffers...")
    buffers_df = pd.read_csv(DATA_DIR / "sample_buffers.csv")
    print(f"  {len(buffers_df)} buffers cargados.")

    start_date = date.today()
    horizon_weeks = 78  # ~18 meses

    print(f"\nSimulando {horizon_weeks} semanas desde {start_date}...")
    all_states = simulate_all_buffers(buffers_df, start_date=start_date, horizon_weeks=horizon_weeks)

    # Quick console summary
    print("\n  Resumen de la simulación:")
    print(f"  {'Buffer':<10} {'Producto':<24} {'Ordenes':>8} {'Qty Total':>12} {'Sem. Roja':>10} {'Stockouts':>10}")
    print(f"  {'-'*76}")
    for buf_id, states in all_states.items():
        orders = [s for s in states if s.order_placed_qty > 0]
        total_qty = sum(s.order_placed_qty for s in orders)
        red_weeks = sum(1 for s in states if s.planning_priority == "red")
        stockouts = sum(1 for s in states if s.stockout)
        print(f"  {buf_id:<10} {states[0].product_name:<24} {len(orders):>8} {total_qty:>12,.0f} {red_weeks:>10} {stockouts:>10}")

    output_path = OUTPUT_DIR / f"proyeccion_compras_18m_{date.today().strftime('%Y%m%d')}.xlsx"
    print(f"\nExportando a Excel...")
    export_to_excel(all_states, buffers_df, output_path)
    print("\nListo.")
