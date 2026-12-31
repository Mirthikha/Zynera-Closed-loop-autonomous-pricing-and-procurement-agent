"""The guardrail gate: every proposed action passes through here before it is executed.

Pure functions. No LLM, no I/O. All limits come from GuardrailConfig.
Precedence: BLOCK > ASK_OWNER > AUTO. Every triggered rule is reported.
"""

from zynera.schemas.actions import (
    GateDecision,
    GateReason,
    GateVerdict,
    PriceAction,
    PurchaseOrderAction,
)
from zynera.schemas.guardrails import GuardrailConfig

# Numerical hygiene only: avoids float noise at exact limit boundaries.
_PRECISION = 9

_SEVERITY = {
    GateVerdict.AUTO: 0,
    GateVerdict.ASK_OWNER: 1,
    GateVerdict.BLOCK: 2,
}


def _combine(reasons: list[GateReason]) -> GateDecision:
    if not reasons:
        return GateDecision(
            verdict=GateVerdict.AUTO,
            reasons=[
                GateReason(
                    code="WITHIN_LIMITS",
                    verdict=GateVerdict.AUTO,
                    message="Within all owner-set limits.",
                )
            ],
        )
    worst = max(reasons, key=lambda reason: _SEVERITY[reason.verdict]).verdict
    return GateDecision(verdict=worst, reasons=reasons)


def evaluate_price_action(action: PriceAction, config: GuardrailConfig) -> GateDecision:
    reasons: list[GateReason] = []
    currency = config.currency

    margin_pct = (action.proposed_price - action.unit_cost) / action.proposed_price * 100
    change_pct = (action.proposed_price - action.current_price) / action.current_price * 100

    if action.mrp is not None and round(action.proposed_price - action.mrp, _PRECISION) > 0:
        reasons.append(
            GateReason(
                code="LEGAL_MRP_CAP",
                verdict=GateVerdict.BLOCK,
                message=(
                    f"Proposed price {currency} {action.proposed_price:,.2f} exceeds the "
                    f"legal MRP ceiling of {currency} {action.mrp:,.2f}."
                ),
            )
        )
    if action.is_clearance:
        if change_pct > 0:
            reasons.append(
                GateReason(
                    code="CLEARANCE_NOT_A_MARKDOWN",
                    verdict=GateVerdict.BLOCK,
                    message="A clearance action must lower the price, not raise it.",
                )
            )
        floor_price = action.unit_cost * config.clearance_min_price_pct_of_cost / 100
        if round(action.proposed_price - floor_price, _PRECISION) < 0:
            reasons.append(
                GateReason(
                    code="CLEARANCE_FLOOR",
                    verdict=GateVerdict.BLOCK,
                    message=(
                        f"Clearance price {currency} {action.proposed_price:,.2f} is below the "
                        f"clearance floor of {currency} {floor_price:,.2f} "
                        f"({config.clearance_min_price_pct_of_cost:g}% of cost)."
                    ),
                )
            )
    else:
        if round(margin_pct, _PRECISION) < config.min_margin_pct:
            reasons.append(
                GateReason(
                    code="MARGIN_FLOOR",
                    verdict=GateVerdict.BLOCK,
                    message=(
                        f"Margin {margin_pct:.1f}% is below the owner's minimum of "
                        f"{config.min_margin_pct:g}%."
                    ),
                )
            )
        if round(change_pct, _PRECISION) > config.max_price_increase_hard_cap_pct:
            reasons.append(
                GateReason(
                    code="PRICE_GOUGING_CAP",
                    verdict=GateVerdict.BLOCK,
                    message=(
                        f"Price increase of {change_pct:.1f}% exceeds the hard cap of "
                        f"{config.max_price_increase_hard_cap_pct:g}%."
                    ),
                )
            )
        elif round(abs(change_pct), _PRECISION) > config.max_auto_price_swing_pct:
            reasons.append(
                GateReason(
                    code="SWING_ABOVE_AUTO_LIMIT",
                    verdict=GateVerdict.ASK_OWNER,
                    message=(
                        f"Price change of {change_pct:+.1f}% is above the automatic limit of "
                        f"{config.max_auto_price_swing_pct:g}%. Owner approval needed."
                    ),
                )
            )

    return _combine(reasons)


def evaluate_purchase_order(
    action: PurchaseOrderAction, config: GuardrailConfig
) -> GateDecision:
    reasons: list[GateReason] = []
    currency = config.currency
    order_value = action.quantity * action.unit_cost

    if not action.supplier_approved:
        reasons.append(
            GateReason(
                code="UNAPPROVED_SUPPLIER",
                verdict=GateVerdict.ASK_OWNER,
                message=f"Supplier {action.supplier_id} is not in the approved network.",
            )
        )
    if round(order_value, _PRECISION) > config.auto_po_budget_cap:
        reasons.append(
            GateReason(
                code="OVER_AUTO_BUDGET",
                verdict=GateVerdict.ASK_OWNER,
                message=(
                    f"Order value {currency} {order_value:,.2f} is above the automatic "
                    f"budget of {currency} {config.auto_po_budget_cap:,.2f}."
                ),
            )
        )

    return _combine(reasons)