"""
Core DDMRP buffer zone calculations and priority logic.

This is the heart of the framework — extracted from stock_buffer.py.

Buffer zones define the operating boundaries of each inventory position:
  Red    → safety stock (covers lead time variability)
  Yellow → replenishment cycle demand (covers demand during DLT)
  Green  → order cycle / MOQ buffer (covers ordering economics)

The three zones stack on top of each other:
  TOP OF GREEN  ← procurement target (never go above this)
  TOP OF YELLOW ← replenishment trigger (NFP below here → order)
  TOP OF RED    ← execution alert (on-hand below here → urgent)
"""

from dataclasses import dataclass


@dataclass
class BufferZones:
    red_base: float
    red_safety: float
    red_zone: float
    yellow_zone: float
    green_zone: float
    top_of_red: float
    top_of_yellow: float
    top_of_green: float


def compute_red_zone(
    dlt: float,
    adu: float,
    lead_time_factor: float,
    variability_factor: float,
) -> tuple[float, float, float]:
    """
    Red Zone = safety stock covering demand variability during lead time.

    red_base   = DLT × ADU × lead_time_factor
    red_safety = red_base × variability_factor
    red_zone   = red_base + red_safety

    lead_time_factor: reflects how variable the lead time itself is.
    variability_factor: reflects how variable the demand is.
    Higher both → larger safety stock.

    Returns (red_base, red_safety, red_zone).
    """
    red_base = dlt * adu * lead_time_factor
    red_safety = red_base * variability_factor
    red_zone = red_base + red_safety
    return red_base, red_safety, red_zone


def compute_yellow_zone(
    dlt: float,
    adu: float,
    method: str = "replenish",
    override_qty: float = 0.0,
) -> float:
    """
    Yellow Zone = demand expected during the replenishment lead time.

    method "replenish" : yellow = DLT × ADU
    method "min_max"   : yellow = 0  (min/max uses only red/green logic)
    method "override"  : yellow = override_qty (manually set by planner)
    """
    if method == "replenish":
        return dlt * adu
    elif method == "min_max":
        return 0.0
    elif method == "override":
        return max(0.0, override_qty)
    else:
        raise ValueError(f"Unknown replenishment method: {method!r}")


def compute_green_zone(
    order_cycle: float,
    adu: float,
    dlt: float,
    lead_time_factor: float,
    moq: float = 0.0,
) -> float:
    """
    Green Zone = order cycle / economic quantity buffer.

    green = max(
        order_cycle × ADU,          ← ordering frequency economics
        DLT × ADU × lead_time_factor,  ← lead time coverage
        MOQ                         ← supplier minimum order
    )

    The max() ensures the buffer is large enough to satisfy whichever
    constraint is most binding for this item.
    """
    green_oc = order_cycle * adu
    green_lt = dlt * adu * lead_time_factor
    green_moq = max(0.0, moq)
    return max(green_oc, green_lt, green_moq)


def compute_thresholds(
    red_zone: float,
    yellow_zone: float,
    green_zone: float,
) -> dict[str, float]:
    """
    Stack the three zones to produce planning thresholds.

    top_of_red    = red_zone
    top_of_yellow = red_zone + yellow_zone   ← replenishment trigger
    top_of_green  = top_of_yellow + green_zone ← procurement ceiling
    """
    top_of_red = red_zone
    top_of_yellow = red_zone + yellow_zone
    top_of_green = top_of_yellow + green_zone
    return {
        "top_of_red": top_of_red,
        "top_of_yellow": top_of_yellow,
        "top_of_green": top_of_green,
    }


def compute_buffer_zones(
    dlt: float,
    adu: float,
    lead_time_factor: float,
    variability_factor: float,
    order_cycle: float,
    moq: float = 0.0,
    replenishment_method: str = "replenish",
    yellow_override_qty: float = 0.0,
) -> BufferZones:
    """
    Full buffer zone calculation in one call.

    Returns a BufferZones dataclass with all zone quantities and thresholds.
    """
    red_base, red_safety, red_zone = compute_red_zone(
        dlt, adu, lead_time_factor, variability_factor
    )
    yellow_zone = compute_yellow_zone(
        dlt, adu, replenishment_method, yellow_override_qty
    )
    green_zone = compute_green_zone(order_cycle, adu, dlt, lead_time_factor, moq)
    thresholds = compute_thresholds(red_zone, yellow_zone, green_zone)

    return BufferZones(
        red_base=red_base,
        red_safety=red_safety,
        red_zone=red_zone,
        yellow_zone=yellow_zone,
        green_zone=green_zone,
        top_of_red=thresholds["top_of_red"],
        top_of_yellow=thresholds["top_of_yellow"],
        top_of_green=thresholds["top_of_green"],
    )


def compute_planning_priority(
    nfp: float,
    top_of_yellow: float,
    top_of_red: float,
) -> str:
    """
    Planning priority based on Net Flow Position vs zone thresholds.

    GREEN  → NFP ≥ top_of_yellow  (no action needed)
    YELLOW → NFP ≥ top_of_red     (watch, may need to order soon)
    RED    → NFP < top_of_red     (order immediately)
    """
    if nfp >= top_of_yellow:
        return "green"
    elif nfp >= top_of_red:
        return "yellow"
    else:
        return "red"


def compute_execution_priority(
    on_hand: float,
    top_of_red: float,
) -> str:
    """
    Execution priority based on physical on-hand stock vs red zone.

    Reflects operational urgency — what is already on the shelf.

    GREEN  → on_hand ≥ top_of_red        (comfortable)
    YELLOW → on_hand ≥ top_of_red × 0.5  (watch)
    RED    → on_hand < top_of_red × 0.5  (critical shortage risk)
    """
    if top_of_red == 0:
        return "green"
    if on_hand >= top_of_red:
        return "green"
    elif on_hand >= top_of_red * 0.5:
        return "yellow"
    else:
        return "red"


def compute_nfp_percent(nfp: float, top_of_green: float) -> float:
    """
    NFP expressed as % of top_of_green.
    Provides a normalised 0–100 (can exceed 100) visibility metric.
    """
    if top_of_green == 0:
        return 0.0
    return (nfp / top_of_green) * 100.0
