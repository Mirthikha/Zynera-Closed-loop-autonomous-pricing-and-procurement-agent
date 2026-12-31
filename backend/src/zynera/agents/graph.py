"""Closed-loop multi-agent orchestrator for Zynera."""

from typing import Any

from zynera.adapters.weather import get_weather_snapshot
from zynera.agents.pricing import run_pricing_agent
from zynera.agents.procurement import run_procurement_agent
from zynera.config_loader import load_config
from zynera.db import ZyneraDB
from zynera.engines.pricing import PricingInputs, PricingPolicyConfig
from zynera.engines.verification import verify_inventory_non_negative, verify_price_execution
from zynera.schemas.actions import GateVerdict
from zynera.schemas.catalog import (
    ProductsConfig,
    ScenarioConfig,
    StoreConfig,
    SuppliersConfig,
)
from zynera.schemas.engine_config import QuantityEngineConfig
from zynera.schemas.guardrails import GuardrailConfig
from zynera.schemas.supplier import SupplierQuote, SupplierScoringConfig
from zynera.sim.clock import SimClock
from zynera.sim.ledger import Ledger
from zynera.sim.sales import simulate_sku_sale
from zynera.sim.shocks import resolve_shocks_for_tick


def _load_bundle(scenario_id: str):
    store = load_config("store.grocery.yaml", StoreConfig)
    products = load_config("products.grocery.yaml", ProductsConfig)
    suppliers = load_config("suppliers.grocery.yaml", SuppliersConfig)
    guardrails = load_config("guardrails.default.yaml", GuardrailConfig)
    qty_cfg = load_config("quantity_engine.default.yaml", QuantityEngineConfig)
    scoring_cfg = load_config("supplier_scoring.yaml", SupplierScoringConfig)
    scenario = load_config(f"scenarios/{scenario_id}.yaml", ScenarioConfig)
    return store, products, suppliers, guardrails, qty_cfg, scoring_cfg, scenario


def _build_quotes_by_sku(
    suppliers: SuppliersConfig,
    cost_mult_by_sku: dict[str, float],
) -> dict[str, list[SupplierQuote]]:
    quotes_by_sku: dict[str, list[SupplierQuote]] = {}
    for sup in suppliers.suppliers:
        for offer in sup.offers:
            mult = cost_mult_by_sku.get(offer.sku_id, 1.0)
            quotes_by_sku.setdefault(offer.sku_id, []).append(
                SupplierQuote(
                    supplier_id=sup.supplier_id,
                    unit_price=round(offer.unit_price * mult, 2),
                    lead_time_days=sup.lead_time_days,
                    defect_rate_pct=sup.defect_rate_pct,
                    on_time_rate_pct=sup.on_time_rate_pct,
                    available_qty=offer.available_qty,
                    approved=sup.approved,
                )
            )
    return quotes_by_sku


def reset_simulation(db: ZyneraDB, scenario_id: str) -> dict[str, Any]:
    store, products, _, _, _, _, scenario = _load_bundle(scenario_id)
    sku_states = [
        {
            "sku_id": p.sku_id,
            "name": p.name,
            "category": p.category,
            "base_unit_cost": p.unit_cost,
            "unit_cost": p.unit_cost,
            "current_price": p.current_price,
            "base_daily_velocity": p.base_daily_velocity,
            "current_inventory": p.current_inventory,
            "storage_capacity": p.storage_capacity,
            "safety_stock": p.safety_stock,
            "shelf_life_days": p.shelf_life_days,
            "days_to_expiry": p.days_to_expiry,
            "last_verdict": "auto",
            "last_action": "Initialized",
        }
        for p in products.products
    ]
    ledger = Ledger(cash=store.starting_cash)
    clock = SimClock(tick=0, total_ticks=scenario.total_ticks)

    state: dict[str, Any] = {
        "store": store.model_dump(),
        "scenario": scenario.model_dump(),
        "clock": clock.model_dump(),
        "ledger": ledger.model_dump(),
        "weather": {"tick": 0, "condition": scenario.weather_condition, "multiplier": scenario.base_weather_multiplier},
        "skus": sku_states,
        "last_events": [],
    }
    db.reset_all(scenario_id, state)
    return state


def run_next_tick(db: ZyneraDB) -> dict[str, Any]:
    loaded = db.load_state()
    if loaded is None:
        return reset_simulation(db, "heatwave")

    scenario_id, state = loaded
    store, _, suppliers, guardrails, qty_cfg, scoring_cfg, scenario = _load_bundle(scenario_id)
    saved_settings = db.load_owner_settings()
    if saved_settings is not None:
        guardrails = guardrails.model_copy(
            update={
                "min_margin_pct": saved_settings["min_margin_pct"],
                "max_auto_price_swing_pct": saved_settings["max_auto_price_swing_pct"],
                "max_price_increase_hard_cap_pct": saved_settings["max_price_increase_hard_cap_pct"],
                "clearance_min_price_pct_of_cost": saved_settings["clearance_min_price_pct_of_cost"],
                "auto_po_budget_cap": saved_settings["auto_po_budget_cap"],
            }
        )
    policy = PricingPolicyConfig(target_margin_pct=store.target_margin_pct)

    clock = SimClock.model_validate(state["clock"])
    ledger = Ledger.model_validate(state["ledger"])
    if clock.is_finished:
        return state

    tick = clock.advance()
    sku_ids = [s["sku_id"] for s in state["skus"]]
    shocks = resolve_shocks_for_tick(scenario, tick, sku_ids)
    weather = get_weather_snapshot(scenario, tick, shocks.weather_multiplier_by_sku)
    quotes_by_sku = _build_quotes_by_sku(suppliers, shocks.cost_multiplier_by_sku)

    tick_revenue = 0.0
    tick_cogs = 0.0
    tick_stockouts = 0
    tick_po_spend = 0.0

    for sku in state["skus"]:
        sku_id = sku["sku_id"]
        w_mult = shocks.weather_multiplier_by_sku[sku_id]
        c_mult = shocks.cost_multiplier_by_sku[sku_id]
        sku["unit_cost"] = round(sku["base_unit_cost"] * c_mult, 2)
        if sku_id in shocks.expiry_override_by_sku:
            sku["days_to_expiry"] = shocks.expiry_override_by_sku[sku_id]

        # --- 1. Pricing Agent ---
        p_prop = run_pricing_agent(
            PricingInputs(
                sku_id=sku_id,
                unit_cost=sku["unit_cost"],
                current_price=sku["current_price"],
                weather_multiplier=w_mult,
                days_to_expiry=sku["days_to_expiry"],
            ),
            policy=policy,
            guardrails=guardrails,
        )
        p_verdict = p_prop.decision.verdict
        sku["last_verdict"] = p_verdict.value
        sku["last_action"] = f"Price -> {p_prop.action.proposed_price:.2f} ({p_prop.strategy})"

        if p_verdict is GateVerdict.AUTO:
            v_rep = verify_price_execution(p_prop.action, p_prop.decision, guardrails)
            if v_rep.passed:
                sku["current_price"] = p_prop.action.proposed_price
            db.log_audit(
                tick=tick,
                category="pricing",
                sku_id=sku_id,
                verdict=p_verdict.value,
                message=p_prop.explanation,
                details=p_prop.action.model_dump(),
            )
        elif p_verdict is GateVerdict.ASK_OWNER:
            db.add_approval(
                tick=tick,
                action_type="price_change",
                sku_id=sku_id,
                payload=p_prop.action.model_dump(),
                reasons=[r.model_dump(mode="json") for r in p_prop.decision.reasons],
            )
            db.log_audit(
                tick=tick,
                category="pricing",
                sku_id=sku_id,
                verdict=p_verdict.value,
                message=p_prop.explanation,
                details=p_prop.action.model_dump(),
            )
        else:
            db.log_audit(
                tick=tick,
                category="pricing",
                sku_id=sku_id,
                verdict=p_verdict.value,
                message=p_prop.explanation,
                details=p_prop.action.model_dump(),
            )

        # --- 2. Procurement Agent ---
        po_prop = run_procurement_agent(
            sku_id=sku_id,
            base_daily_velocity=sku["base_daily_velocity"],
            weather_multiplier=w_mult,
            region_multiplier=store.region_multiplier,
            demand_horizon_days=store.demand_horizon_days,
            safety_stock=sku["safety_stock"],
            current_inventory=sku["current_inventory"],
            storage_capacity=sku["storage_capacity"],
            shelf_life_days=sku["shelf_life_days"],
            quotes=quotes_by_sku.get(sku_id, []),
            qty_config=qty_cfg,
            scoring_config=scoring_cfg,
            guardrails=guardrails,
        )
        if po_prop.action is not None and po_prop.decision is not None:
            po_verdict = po_prop.decision.verdict
            if po_verdict is GateVerdict.AUTO:
                sku["current_inventory"] += po_prop.action.quantity
                tick_po_spend += po_prop.action.quantity * po_prop.action.unit_cost
            elif po_verdict is GateVerdict.ASK_OWNER:
                db.add_approval(
                    tick=tick,
                    action_type="purchase_order",
                    sku_id=sku_id,
                    payload=po_prop.action.model_dump(),
                    reasons=[r.model_dump(mode="json") for r in po_prop.decision.reasons],
                )
            db.log_audit(
                tick=tick,
                category="procurement",
                sku_id=sku_id,
                verdict=po_verdict.value,
                message=po_prop.explanation,
                details=po_prop.action.model_dump(),
            )

        # --- 3. Simulate Sales for this Tick ---
        sale = simulate_sku_sale(
            sku_id=sku_id,
            base_daily_velocity=sku["base_daily_velocity"],
            weather_multiplier=w_mult,
            region_multiplier=store.region_multiplier,
            current_inventory=sku["current_inventory"],
            unit_price=sku["current_price"],
            unit_cost=sku["unit_cost"],
        )
        sku["current_inventory"] -= sale.sold_units
        tick_revenue += sale.revenue
        tick_cogs += sale.cogs
        tick_stockouts += sale.stockout_units

    # --- 4. Verify & Record Ledger ---
    inv_check = verify_inventory_non_negative({s["sku_id"]: s["current_inventory"] for s in state["skus"]})
    if not inv_check.passed:
        raise RuntimeError(f"Inventory invariant failed: {inv_check.violations}")

    total_inv = sum(s["current_inventory"] for s in state["skus"])
    ledger.record_tick(
        tick=tick,
        revenue=tick_revenue,
        cogs=tick_cogs,
        stockouts=tick_stockouts,
        po_spend=tick_po_spend,
        total_inventory=total_inv,
        events=shocks.events,
    )

    state["clock"] = clock.model_dump()
    state["ledger"] = ledger.model_dump()
    state["weather"] = weather.model_dump()
    state["last_events"] = shocks.events
    db.save_state(scenario_id, state)
    return state


def resolve_approval(db: ZyneraDB, approval_id: int, decision: str) -> dict[str, Any]:
    """Approve or reject a pending ASK_OWNER item and execute if approved."""
    approval = db.get_approval(approval_id)
    if approval is None:
        raise ValueError(f"Approval {approval_id} not found")
    if approval["status"] != "pending":
        return approval

    loaded = db.load_state()
    if loaded is None:
        raise ValueError("No active simulation state")
    scenario_id, state = loaded

    if decision == "approve":
        payload = approval["payload"]
        sku = next((s for s in state["skus"] if s["sku_id"] == approval["sku_id"]), None)
        if sku is not None:
            if approval["action_type"] == "price_change":
                sku["current_price"] = payload["proposed_price"]
                sku["last_verdict"] = "auto"
                sku["last_action"] = f"Owner approved price -> {payload['proposed_price']:.2f}"
            elif approval["action_type"] == "purchase_order":
                sku["current_inventory"] += int(payload["quantity"])
                ledger = Ledger.model_validate(state["ledger"])
                spend = round(int(payload["quantity"]) * float(payload["unit_cost"]), 2)
                ledger.total_po_spend = round(ledger.total_po_spend + spend, 2)
                ledger.cash = round(ledger.cash - spend, 2)
                state["ledger"] = ledger.model_dump()
                sku["last_action"] = f"Owner approved PO +{payload['quantity']} units"
        db.save_state(scenario_id, state)
        db.update_approval_status(approval_id, "approved")
        db.log_audit(
            tick=approval["tick"],
            category=approval["action_type"],
            sku_id=approval["sku_id"],
            verdict="approved",
            message=f"Owner APPROVED {approval['action_type']} for {approval['sku_id']}.",
            details=payload,
        )
    else:
        db.update_approval_status(approval_id, "rejected")
        db.log_audit(
            tick=approval["tick"],
            category=approval["action_type"],
            sku_id=approval["sku_id"],
            verdict="rejected",
            message=f"Owner REJECTED {approval['action_type']} for {approval['sku_id']}.",
            details=approval["payload"],
        )

    return db.get_approval(approval_id)  # type: ignore[return-value]