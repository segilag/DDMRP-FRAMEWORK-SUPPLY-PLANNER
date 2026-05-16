# DDMRP Formulas Reference

Extracted from OCA/ddmrp (Odoo 18.0) — standalone Python implementation.

---

## 1. Average Daily Usage (ADU)

**Business meaning:** How many units per day does this item consume on average?
ADU is the demand signal that drives all buffer sizing.

| Method | Formula | When to use |
|--------|---------|-------------|
| Fixed | `ADU = fixed_value` | Stable demand, known rate |
| Past | `ADU = Σ(demand[-horizon:]) / horizon_days` | Demand is historical-driven |
| Future | `ADU = Σ(forecast[:horizon]) / horizon_days` | Forecast-driven, new products |
| Blended | `ADU = (past_ADU × w_past + future_ADU × w_future) / (w_past + w_future)` | Balanced signal |

---

## 2. Decoupled Lead Time (DLT)

**Business meaning:** The longest unprotected time a buffer must cover before receiving replenishment.
Stops at any upstream buffered item (decoupling point).

```
# For purchased items:
DLT = supplier_lead_time_days

# For manufactured items:
DLT = production_delay + max(DLT of each component path)

# Rule: if component has its own buffer → DLT contribution = 0
#        (decoupling point absorbs variability)
```

---

## 3. Buffer Zone Calculations

### Red Zone — Safety Stock

```
red_base   = DLT × ADU × lead_time_factor
red_safety = red_base × variability_factor
red_zone   = red_base + red_safety
```

- `lead_time_factor`: how variable is the lead time? (low=0.1, medium=0.5, high=1.0)
- `variability_factor`: how variable is the demand? (low=0.25, medium=0.5, high=0.75)

### Yellow Zone — Replenishment Coverage

```
# Replenish method:
yellow_zone = DLT × ADU

# Min-Max method:
yellow_zone = 0

# Override method:
yellow_zone = manual_value
```

### Green Zone — Order Cycle Buffer

```
green_zone = max(
    order_cycle_days × ADU,        ← ordering frequency
    DLT × ADU × lead_time_factor,  ← lead time coverage
    minimum_order_quantity          ← supplier minimum
)
```

---

## 4. Zone Thresholds

```
top_of_red    = red_zone
top_of_yellow = red_zone + yellow_zone   ← REPLENISHMENT TRIGGER
top_of_green  = top_of_yellow + green_zone  ← ORDER TARGET
```

Visual:
```
|████████████████████████████████████████| ← TOP OF GREEN (order up to here)
|████████████████████████|                ← TOP OF YELLOW (trigger)
|████████████|                            ← TOP OF RED (execution alert)
  RED ZONE   | YELLOW ZONE |  GREEN ZONE |
```

---

## 5. Net Flow Position (NFP)

**Business meaning:** "If all open orders arrive and all demand ships, where will inventory land?"

```
NFP = on_hand_unreserved + incoming_within_DLT - qualified_demand
NFP_pct = (NFP / top_of_green) × 100
```

- `incoming_within_DLT`: open POs/MOs expected within the DLT horizon
- `qualified_demand`: confirmed outbound orders + demand spikes above threshold

---

## 6. Planning Priority

```
NFP >= top_of_yellow  →  GREEN  (no action)
NFP >= top_of_red     →  YELLOW (watch)
NFP <  top_of_red     →  RED    (order now)
```

---

## 7. Execution Priority

Based on physical on-hand (not NFP) — reflects operational urgency.

```
on_hand >= top_of_red         →  GREEN  (safe)
on_hand >= top_of_red × 0.5   →  YELLOW (watch)
on_hand <  top_of_red × 0.5   →  RED    (critical)
```

---

## 8. Replenishment Recommendation

```
# Trigger condition:
replenish = (NFP < top_of_yellow)

# Quantity:
raw_qty = top_of_green - NFP - qty_in_progress

# After constraints:
qty = apply_capacity_constraint(raw_qty, storage_limit, on_hand)
qty = apply_moq(qty, minimum_order_qty)
qty = apply_max_order_qty(qty, max_order_qty)
qty = round_up(qty, rounding_unit)
```

- `qty_in_progress`: open POs/MOs already created — avoids double ordering

---

## 9. Dynamic Adjustment Factors

All factors are **multiplicative** and **date-scoped**. Multiple factors of the same type are combined with multiplication.

| Factor | Applied to | Formula |
|--------|-----------|---------|
| DAF (Demand) | ADU | `ADU_adj = ADU × ∏(active DAF values)` |
| P.DAF (Parent DAF) | ADU | `ADU_adj = ADU + Σ(parent extra_demands)` (additive) |
| LTAF (Lead Time) | DLT | `DLT_adj = DLT × ∏(active LTAF values)` |
| RZAF (Red Zone) | red_zone | `red_adj = red_zone × ∏(active RZAF values)` |
| YZAF (Yellow Zone) | yellow_zone | `yellow_adj = yellow_zone × ∏(active YZAF values)` |
| GZAF (Green Zone) | green_zone | `green_adj = green_zone × ∏(active GZAF values)` |

Thresholds are recomputed after each zone adjustment.

**DAF BOM Explosion:**
When a parent buffer has DAF applied, extra demand propagates to components:
```
component_extra_demand = parent_extra_demand × qty_per_in_BOM
component_date_start   = parent_date_start - component_lead_time
```

---

## 10. Coverage Days

```
coverage_days = on_hand / ADU
coverage_vs_dlt = coverage_days / DLT

# coverage_vs_dlt < 1.0 → inventory won't last until next replenishment
```

---

## 11. Flow Index (Demand Frequency)

```
demand_frequency = (days_with_demand / total_days) × 100

Groups (default):
  80–100%  → Very High Flow
  50–80%   → High Flow
  20–50%   → Medium Flow
  5–20%    → Low Flow
  0–5%     → Very Low Flow (slow mover)
```

---

## Complete Calculation Flow

```
Input: ADU, DLT, lead_time_factor, variability_factor,
       order_cycle, MOQ, on_hand, incoming_qty, demand

Step 1:  ADU  ← compute_adu(method, history, forecast)
Step 2:  DLT  ← compute_dlt(product, bom, supplier_lt, buffered_set)
Step 3:  Apply LTAF if date-active → DLT_adj
Step 4:  Apply DAF if date-active → ADU_adj
Step 5:  red_zone   ← DLT_adj × ADU_adj × LTF + red_base × VarF
Step 6:  yellow_zone ← DLT_adj × ADU_adj
Step 7:  green_zone  ← max(OC × ADU_adj, DLT_adj × ADU_adj × LTF, MOQ)
Step 8:  Apply RZAF / YZAF / GZAF if date-active
Step 9:  top_of_red/yellow/green ← stack zones
Step 10: NFP ← on_hand + incoming_within_DLT - qualified_demand
Step 11: planning_priority ← compare(NFP, thresholds)
Step 12: execution_priority ← compare(on_hand, top_of_red)
Step 13: IF NFP < top_of_yellow → recommended_qty ← top_of_green - NFP - in_progress
Step 14: Apply purchasing constraints → final_qty
Step 15: Generate PurchaseSuggestion
```
