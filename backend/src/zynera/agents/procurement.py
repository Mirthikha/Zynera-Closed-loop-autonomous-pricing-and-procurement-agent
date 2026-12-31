"""Procurement agent: ranks suppliers, sizes orders, and checks the guardrail gate."""

from pydantic import BaseModel, ConfigDict

from zynera.adapters.llm import format_decision_explanation
from zynera.engines.quantity import QuantityInputs, QuantityResult, calculate_optimal_order_qty
from zynera.engines.supplier_scoring import rank_suppliers
from zynera.guardrails.gate import evaluate_purchase_order
from zynera.schemas.actions import GateDecision, PurchaseOrderAction
from zynera.schemas.engine_config import QuantityEngineConfig
from zynera.schemas.guardrails import GuardrailConfig
from zynera.schemas.supplier import ScoredSupplier, SupplierQuote, SupplierScoringConfig


class ProcurementProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    sku_id: str
    quantity_result: QuantityResult
    selected_supplier: ScoredSupplier | None
    action: PurchaseOrderAction | None
    decision: GateDecision | None
    explanation: str


def run_procurement_agent(
    sku_id: str,
    base_daily_velocity: float,
    weather_multiplier: float,
    region_multiplier: float,
    demand_horizon_days: float,
    safety_stock: float,
    current_inventory: int,
    storage_capacity: int,
    shelf_life_days: float | None,
    quotes: list[SupplierQuote],
    qty_config: QuantityEngineConfig,
    scoring_config: SupplierScoringConfig,
    guardrails: GuardrailConfig,
) -> ProcurementProposal:
    # Estimate lead time from approved quotes first (fallback to any quote if none approved).
    approved_quotes = [q for q in quotes if q.approved]
    pool = approved_quotes if approved_quotes else quotes
    est_lead_time = min((q.lead_time_days for q in pool), default=1.0)

    qty_result = calculate_optimal_order_qty(
        QuantityInputs(
            base_daily_velocity=base_daily_velocity,
            weather_multiplier=weather_multiplier,
            region_multiplier=region_multiplier,
            demand_horizon_days=demand_horizon_days,
            lead_time_days=est_lead_time,
            safety_stock=safety_stock,
            current_inventory=float(current_inventory),
            storage_capacity=float(storage_capacity),
            shelf_life_days=shelf_life_days,
        ),
        qty_config,
    )

    if qty_result.order_qty <= 0 or not quotes:
        return ProcurementProposal(
            sku_id=sku_id,
            quantity_result=qty_result,
            selected_supplier=None,
            action=None,
            decision=None,
            explanation=f"ProcurementAgent on {sku_id}: no reorder needed (binding: {qty_result.binding_constraint}).",
        )

    # Tier-1 policy: rank approved suppliers first; only fall back to unapproved if none can fulfill.
    ranking = rank_suppliers(approved_quotes, qty_result.order_qty, scoring_config)
    if ranking.best is None:
        ranking = rank_suppliers(quotes, qty_result.order_qty, scoring_config)

    if ranking.best is None:
        return ProcurementProposal(
            sku_id=sku_id,
            quantity_result=qty_result,
            selected_supplier=None,
            action=None,
            decision=None,
            explanation=f"ProcurementAgent on {sku_id}: no feasible supplier for {qty_result.order_qty} units.",
        )

    best = ranking.best
    action = PurchaseOrderAction(
        sku_id=sku_id,
        supplier_id=best.quote.supplier_id,
        quantity=qty_result.order_qty,
        unit_cost=best.quote.unit_price,
        supplier_approved=best.quote.approved,
    )
    decision = evaluate_purchase_order(action, guardrails)
    rationale = (
        f"Ordering {qty_result.order_qty} units from {best.quote.supplier_id} "
        f"@ {best.quote.unit_price:.2f} (score {best.total_score:.2f}, binding: {qty_result.binding_constraint})."
    )
    explanation = format_decision_explanation(
        actor="ProcurementAgent",
        sku_id=sku_id,
        engine_rationale=rationale,
        decision=decision,
    )
    return ProcurementProposal(
        sku_id=sku_id,
        quantity_result=qty_result,
        selected_supplier=best,
        action=action,
        decision=decision,
        explanation=explanation,
    )