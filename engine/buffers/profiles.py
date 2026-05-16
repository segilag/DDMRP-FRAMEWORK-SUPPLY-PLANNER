from dataclasses import dataclass, field
from typing import Literal


ReplenishmentMethod = Literal["replenish", "min_max", "override"]
ItemType = Literal["purchased", "manufactured", "distributed"]


@dataclass
class LeadTimeFactor:
    name: str
    factor: float  # multiplier applied to DLT in red/green zone formulas


@dataclass
class VariabilityFactor:
    name: str
    factor: float  # multiplier applied to red base to compute red safety stock


@dataclass
class BufferProfile:
    """
    Defines the planning parameters that shape buffer zone sizing.

    lead_time_factor: scales DLT contribution in red and green zones.
    variability_factor: scales the safety stock portion of the red zone.
    replenishment_method:
        "replenish"  — yellow zone = DLT × ADU
        "min_max"    — yellow zone = 0 (pure min/max logic)
        "override"   — yellow zone supplied manually
    item_type determines the DLT source:
        "purchased"      — supplier lead time
        "manufactured"   — BOM critical path
        "distributed"    — manually configured transit days
    """
    name: str
    replenishment_method: ReplenishmentMethod = "replenish"
    item_type: ItemType = "purchased"
    lead_time_factor: float = 0.5
    variability_factor: float = 0.5

    def display_name(self) -> str:
        return (
            f"{self.replenishment_method}_{self.item_type}"
            f"_LT{self.lead_time_factor}_Var{self.variability_factor}"
        )


LEAD_TIME_FACTORS = {
    "low":    LeadTimeFactor("Low", 0.1),
    "medium": LeadTimeFactor("Medium", 0.5),
    "high":   LeadTimeFactor("High", 1.0),
}

VARIABILITY_FACTORS = {
    "low":    VariabilityFactor("Low", 0.25),
    "medium": VariabilityFactor("Medium", 0.50),
    "high":   VariabilityFactor("High", 0.75),
}
