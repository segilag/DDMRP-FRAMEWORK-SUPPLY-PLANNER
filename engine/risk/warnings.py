"""
Warning System — rule-based risk alerts on buffer state.

Extracted from ddmrp_warning module.

Planners define rules as Python expressions evaluated against each buffer's
state dict. Warnings surface exceptions that need human attention beyond
the standard red/yellow/green color coding.

Examples of useful rules:
  - "coverage_days < dlt"           → stockout before next replenishment
  - "nfp_pct < 0"                   → NFP is negative (demand exceeds all supply)
  - "on_hand == 0"                   → physical stockout right now
  - "recommended_qty > 0 and planning_priority == 'red'"  → urgent order needed
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


@dataclass
class WarningRule:
    """
    A named rule that fires when expression evaluates to True for a buffer.

    expression: any valid Python expression referencing buffer fields as variables.
    severity:   "low" | "medium" | "high"
    """
    name: str
    expression: str
    severity: str = "medium"
    description: str = ""


@dataclass
class WarningAlert:
    buffer_id: str
    rule_name: str
    severity: str
    expression: str
    buffer_snapshot: dict = field(default_factory=dict)


BUILTIN_RULES = [
    WarningRule(
        name="Physical Stockout",
        expression="on_hand <= 0",
        severity="high",
        description="No physical inventory at the buffer location.",
    ),
    WarningRule(
        name="Negative NFP",
        expression="nfp < 0",
        severity="high",
        description="Demand exceeds all available + incoming supply.",
    ),
    WarningRule(
        name="Coverage Below DLT",
        expression="coverage_days < dlt and dlt > 0",
        severity="high",
        description="On-hand won't last until next replenishment arrives.",
    ),
    WarningRule(
        name="Red Planning Priority",
        expression="planning_priority == 'red'",
        severity="medium",
        description="NFP is below top of red — immediate order required.",
    ),
    WarningRule(
        name="Excess Stock",
        expression="on_hand > top_of_green * 1.5",
        severity="low",
        description="On-hand is 50% above the top of green — overstock risk.",
    ),
]


def evaluate_warnings(
    buffer: dict[str, Any],
    rules: list[WarningRule] = None,
    include_builtins: bool = True,
) -> list[WarningAlert]:
    """
    Evaluate all rules against a single buffer state dict.

    buffer: dict with keys matching buffer field names (nfp, on_hand, etc.)
    rules:  custom rules to evaluate (in addition to built-ins if include_builtins=True)

    Returns a list of WarningAlert for every rule that fired.
    """
    all_rules = []
    if include_builtins:
        all_rules.extend(BUILTIN_RULES)
    if rules:
        all_rules.extend(rules)

    buffer_id = buffer.get("buffer_id", "unknown")
    alerts = []

    for rule in all_rules:
        try:
            fired = bool(eval(rule.expression, {"__builtins__": {}}, buffer))  # noqa: S307
        except Exception:
            fired = False

        if fired:
            alerts.append(WarningAlert(
                buffer_id=buffer_id,
                rule_name=rule.name,
                severity=rule.severity,
                expression=rule.expression,
                buffer_snapshot=dict(buffer),
            ))

    return alerts


def evaluate_warnings_batch(
    buffers: list[dict[str, Any]],
    rules: list[WarningRule] = None,
    include_builtins: bool = True,
) -> list[WarningAlert]:
    """Evaluate warnings across a list of buffer dicts."""
    alerts = []
    for buf in buffers:
        alerts.extend(evaluate_warnings(buf, rules, include_builtins))
    return alerts
