import pytest

from zynera.engines.pricing import PricingInputs, PricingPolicyConfig, propose_price
from zynera.engines.verification import verify_inventory_non_negative, verify_price_execution
from zynera.guardrails.gate import evaluate_price_action
from zynera.schemas.actions import GateDecision, GateReason, GateVerdict, PriceAction
from zynera.schemas.guardrails import GuardrailConfig

POLICY = PricingPolicyConfig(target_margin_pct=20)
GUARDRAILS = GuardrailConfig(
    currency="INR",
    min_margin_pct=10,
    max_auto_price_swing_pct=5,
    max_price_increase_hard_cap_pct=20,
    clearance_min_price_pct_of_cost=60,
    auto_po_budget_cap=5000,
)


def test_target_margin_pricing():
    res = propose_price(
        PricingInputs(sku_id="rice", unit_cost=80, current_price=100, weather_multiplier=1.0),
        POLICY,
    )
    assert res.strategy == "target_margin"
    assert res.action.proposed_price == pytest.approx(100.0)
    assert not res.action.is_clearance


def test_heatwave_demand_uplift():
    res = propose_price(
        PricingInputs(sku_id="cold_drink", unit_cost=80, current_price=100, weather_multiplier=1.6),
        POLICY,
    )
    assert res.strategy == "demand_uplift"
    assert res.action.proposed_price > 100.0


def test_clearance_and_critical_clearance():
    normal_cl = propose_price(
        PricingInputs(
            sku_id="milk", unit_cost=40, current_price=50, weather_multiplier=1.0, days_to_expiry=0.8
        ),
        POLICY,
    )
    assert normal_cl.strategy == "clearance"
    assert normal_cl.action.is_clearance
    assert normal_cl.action.proposed_price == pytest.approx(37.5)

    crit_cl = propose_price(
        PricingInputs(
            sku_id="bread", unit_cost=30, current_price=40, weather_multiplier=1.0, days_to_expiry=0.3
        ),
        POLICY,
    )
    assert crit_cl.strategy == "critical_clearance"
    assert crit_cl.action.proposed_price == pytest.approx(24.0)


def test_verification_catches_non_auto_execution():
    action = PriceAction(sku_id="milk", current_price=100, proposed_price=110, unit_cost=50)
    decision = evaluate_price_action(action, GUARDRAILS)
    assert decision.verdict is GateVerdict.ASK_OWNER
    report = verify_price_execution(action, decision, GUARDRAILS)
    assert not report.passed


def test_verification_passes_valid_auto_execution():
    action = PriceAction(sku_id="milk", current_price=100, proposed_price=102, unit_cost=80)
    decision = evaluate_price_action(action, GUARDRAILS)
    report = verify_price_execution(action, decision, GUARDRAILS)
    assert report.passed


def test_verify_inventory_non_negative():
    assert verify_inventory_non_negative({"milk": 10, "rice": 0}).passed
    assert not verify_inventory_non_negative({"milk": -1}).passed