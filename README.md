# supply-planning-framework

**Standalone DDMRP engine extracted from Odoo — pure Python, no ERP required.**

A reverse-engineered supply planning framework built by extracting the core business logic from the [OCA/ddmrp](https://github.com/OCA/ddmrp) Odoo module (v18.0) and rewriting it as clean, decoupled Python + pandas — ready for any data source, any frontend, any team.

---

## What is DDMRP?

**Demand Driven Material Requirements Planning** is a modern supply chain methodology that replaces traditional MRP with dynamic inventory buffers positioned at strategic decoupling points. It answers one question continuously:

> *"Do I need to order today, and how much?"*

It does this through three zones (Red / Yellow / Green) and a real-time signal called **Net Flow Position (NFP)**.

---

## Why this exists

Most DDMRP implementations are locked inside ERPs (SAP, Odoo, Oracle). The formulas are buried under thousands of lines of ORM code, XML views, and framework abstractions.

This project extracts **only the math** — the formulas, the replenishment logic, the buffer calculations — and makes them available as transparent, explainable Python functions that work with pandas DataFrames.

---

## Key formulas implemented

```
# Buffer Zones
red_base    = DLT × ADU × lead_time_factor
red_safety  = red_base × variability_factor
red_zone    = red_base + red_safety

yellow_zone = DLT × ADU                         (replenish method)
green_zone  = max(order_cycle×ADU, DLT×ADU×LTF, MOQ)

top_of_red    = red_zone
top_of_yellow = red_zone + yellow_zone           ← replenishment trigger
top_of_green  = top_of_yellow + green_zone       ← order target ceiling

# Net Flow Position
NFP     = on_hand + incoming_within_DLT - qualified_demand
NFP_pct = (NFP / top_of_green) × 100

# Replenishment
trigger          = NFP < top_of_yellow
recommended_qty  = top_of_green - NFP - qty_in_progress

# Coverage
coverage_days = on_hand / ADU
```

---

## Project structure

```
supply-planning-framework/
│
├── engine/
│   ├── buffers/
│   │   ├── buffer.py        # Red/Yellow/Green zone calculations + priorities
│   │   ├── adu.py           # ADU: fixed, past, future, blended
│   │   ├── profiles.py      # Buffer profiles (LT factor, variability)
│   │   ├── adjustments.py   # DAF, LTAF, RZAF, YZAF, GZAF dynamic factors
│   │   └── nfp.py           # NetFlowEngine — batch processing on DataFrames
│   │
│   ├── replenishment/
│   │   ├── recommender.py   # Replenishment trigger + quantity logic
│   │   └── constraints.py   # MOQ, rounding, capacity constraints
│   │
│   ├── projections/
│   │   ├── dlt.py           # Decoupled Lead Time via recursive BOM explosion
│   │   └── coverage.py      # Coverage days projection
│   │
│   ├── risk/
│   │   ├── warnings.py      # Rule-based risk alerts
│   │   └── flow_index.py    # Flow index / demand frequency classification
│   │
│   ├── simulation/
│   │   └── scenario.py      # Week-by-week buffer simulation engine
│   │
│   └── purchasing/
│       └── purchase_suggestion.py  # Structured PO recommendations
│
├── apps/
│   └── purchase_projection_18m.py  # 18-month simulation → 6-sheet Excel
│
├── docs/
│   └── formulas.md          # All DDMRP formulas with business explanation
│
├── data/
│   ├── sample_buffers.csv   # Sample data (8 buffers)
│   └── sample_bom.json      # Sample BOM for DLT calculation
│
└── main.py                  # End-to-end demo
```

---

## Quick start

```bash
git clone https://github.com/segilag/supply-planning-framework
cd supply-planning-framework
pip install pandas openpyxl

# Run the demo
python main.py

# Generate 18-month Excel projection
python apps/purchase_projection_18m.py
```

**Requirements:** Python 3.10+ · pandas · openpyxl

---

## Demo output

Running `main.py` with the sample data produces:

```
Buffer     Product                  ADU   DLT     TOR     TOY     TOG   On Hand     NFP   NFP%    Plan    Exec
BUF-001    Pump Motor 5HP          10.0    14     105     245     315       120      80   25.4%    RED   GREEN
BUF-003    Control Board v3         5.0    21     184     289     394        30     -30   -7.6%    RED     RED
BUF-005    Assembly Kit Omega       3.0    30     135     225     315         0      -5   -1.6%    RED     RED
BUF-006    O-Ring Pack 50mm       100.0     5     156     656    1156      2000    2200  190.3%  GREEN   GREEN
```

Running `apps/purchase_projection_18m.py` generates a color-coded Excel with:

| Sheet | Content |
|---|---|
| Resumen Ejecutivo | KPIs per buffer across 18 months |
| Inventario Semanal | Weekly on-hand heatmap (red/yellow/green) |
| NFP% Semanal | Weekly NFP% heatmap |
| Ordenes de Compra | All triggered purchase orders with dates |
| Detalle por Buffer | Full week-by-week detail |
| Alertas de Riesgo | Stockouts, negative NFP, excess stock |

---

## Concepts implemented

| Concept | Module |
|---|---|
| Average Daily Usage (ADU) — 4 methods | `engine/buffers/adu.py` |
| Decoupled Lead Time (DLT) via BOM | `engine/projections/dlt.py` |
| Red / Yellow / Green zone sizing | `engine/buffers/buffer.py` |
| Net Flow Position (NFP) | `engine/buffers/nfp.py` |
| Planning & Execution Priority | `engine/buffers/buffer.py` |
| Dynamic Adjustment Factors (DAF/LTAF/RZAF/YZAF/GZAF) | `engine/buffers/adjustments.py` |
| Replenishment trigger + quantity | `engine/replenishment/recommender.py` |
| Purchase constraints (MOQ, rounding, capacity) | `engine/replenishment/constraints.py` |
| Coverage days projection | `engine/projections/coverage.py` |
| Risk warnings (rule-based) | `engine/risk/warnings.py` |
| Flow index / demand classification | `engine/risk/flow_index.py` |
| 18-month weekly simulation | `engine/simulation/scenario.py` |
| Purchase suggestion generation | `engine/purchasing/purchase_suggestion.py` |

---

## Source

Business logic extracted and adapted from [OCA/ddmrp](https://github.com/OCA/ddmrp) — Odoo Community Association, AGPL-3.0.

This framework reuses the mathematical logic and business rules. No Odoo code runs here.

---

## License

MIT — use it, adapt it, integrate it into your own supply planning stack.

---

*Built by a supply chain planner, for supply chain planners.*
*No MBA required. No ERP license required.*
