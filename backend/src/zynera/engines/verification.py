"""Deterministic post-decision verification engine.

Verifies invariants before/after committing an agent tick to the ledger.
Pure functions: no LLM, no I/O.
"""

from pydantic import BaseModel, ConfigDict

from zynera.schemas.actions import GateDecision, GateVerdict, PriceAction
from zynera.schemas.guardrails import GuardrailConfig


class VerificationReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    passed: bool
    violations: list[str]


def verify_price_execution(
    action: PriceAction,
    decision: GateDecision,
    config: GuardrailConfig,
) -> VerificationReport:
    """Confirm that an executed price change did not violate any guardrail invariant."""
    violations: list[str] = []

    if decision.verdict is not GateVerdict.AUTO:
        violations.append(
            f"{action.sku_id}: executed price action had non-AUTO verdict '{decision.verdict.value}'."
        )

    if action.is_clearance:
        floor_price = action.unit_cost * config.clearance_min_price_pct_of_cost / 100.0
        if action.proposed_price < floor_price - 1e-6:
            violations.append(
                f"{action.sku_id}: clearance price {action.proposed_price:.2f} below floor {floor_price:.2f}."
            )
    else:
        margin_pct = (action.proposed_price - action.unit_cost) / action.proposed_price * 100.0
        if margin_pct < config.min_margin_pct - 1e-6:
            violations.append(
                f"{action.sku_id}: margin {margin_pct:.1f}% below floor {config.min_margin_pct:g}%."
            )

    return VerificationReport(passed=len(violations) == 0, violations=violations)


def verify_inventory_non_negative(inventory_by_sku: dict[str, int]) -> VerificationReport:
    """Confirm no SKU has negative stock after simulation updates."""
    violations = [
        f"{sku_id}: negative inventory ({qty})."
        for sku_id, qty in inventory_by_sku.items()
        if qty < 0
    ]
    return VerificationReport(passed=len(violations) == 0, violations=violations)