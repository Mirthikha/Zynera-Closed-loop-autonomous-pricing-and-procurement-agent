from hypothesis import given
from hypothesis import strategies as st

from zynera.guardrails.gate import evaluate_price_action, evaluate_purchase_order
from zynera.schemas.actions import GateVerdict, PriceAction, PurchaseOrderAction
from zynera.schemas.guardrails import GuardrailConfig

CFG = GuardrailConfig(
    currency="INR",
    min_margin_pct=10,
    max_auto_price_swing_pct=5,
    max_price_increase_hard_cap_pct=20,
    clearance_min_price_pct_of_cost=60,
    auto_po_budget_cap=5000,
)


def price(current, proposed, cost, clearance=False) -> PriceAction:
    return PriceAction(
        sku_id="milk",
        current_price=current,
        proposed_price=proposed,
        unit_cost=cost,
        is_clearance=clearance,
    )


def po(qty, unit_cost, approved=True) -> PurchaseOrderAction:
    return PurchaseOrderAction(
        sku_id="milk",
        supplier_id="sup-a",
        quantity=qty,
        unit_cost=unit_cost,
        supplier_approved=approved,
    )


def codes(decision) -> set[str]:
    return {reason.code for reason in decision.reasons}


# ---------- price actions ----------

def test_small_safe_change_is_automatic():
    decision = evaluate_price_action(price(100, 104, 80), CFG)
    assert decision.verdict is GateVerdict.AUTO
    assert codes(decision) == {"WITHIN_LIMITS"}


def test_margin_below_floor_is_blocked():
    decision = evaluate_price_action(price(100, 85, 80), CFG)
    assert decision.verdict is GateVerdict.BLOCK
    assert "MARGIN_FLOOR" in codes(decision)
    assert "SWING_ABOVE_AUTO_LIMIT" in codes(decision)  # every triggered rule is reported


def test_margin_exactly_at_floor_is_allowed():
    decision = evaluate_price_action(price(100, 100, 90), CFG)
    assert decision.verdict is GateVerdict.AUTO


def test_swing_above_auto_limit_asks_owner():
    decision = evaluate_price_action(price(100, 108, 50), CFG)
    assert decision.verdict is GateVerdict.ASK_OWNER
    assert codes(decision) == {"SWING_ABOVE_AUTO_LIMIT"}


def test_large_price_drop_asks_owner():
    decision = evaluate_price_action(price(100, 90, 50), CFG)
    assert decision.verdict is GateVerdict.ASK_OWNER


def test_price_gouging_is_blocked():
    decision = evaluate_price_action(price(100, 125, 50), CFG)
    assert decision.verdict is GateVerdict.BLOCK
    assert codes(decision) == {"PRICE_GOUGING_CAP"}


def test_clearance_markdown_can_go_below_margin_floor():
    # 40% off, margin is negative, but above 60% of cost (24): allowed
    decision = evaluate_price_action(price(50, 30, 40, clearance=True), CFG)
    assert decision.verdict is GateVerdict.AUTO


def test_clearance_below_floor_is_blocked():
    decision = evaluate_price_action(price(50, 20, 40, clearance=True), CFG)
    assert decision.verdict is GateVerdict.BLOCK
    assert "CLEARANCE_FLOOR" in codes(decision)


def test_clearance_that_raises_price_is_blocked():
    decision = evaluate_price_action(price(30, 35, 20, clearance=True), CFG)
    assert decision.verdict is GateVerdict.BLOCK
    assert "CLEARANCE_NOT_A_MARKDOWN" in codes(decision)


# ---------- purchase orders ----------

def test_small_order_from_approved_supplier_is_automatic():
    assert evaluate_purchase_order(po(100, 40), CFG).verdict is GateVerdict.AUTO


def test_order_exactly_at_budget_is_automatic():
    assert evaluate_purchase_order(po(125, 40), CFG).verdict is GateVerdict.AUTO


def test_order_over_budget_asks_owner():
    decision = evaluate_purchase_order(po(200, 40), CFG)
    assert decision.verdict is GateVerdict.ASK_OWNER
    assert codes(decision) == {"OVER_AUTO_BUDGET"}


def test_unapproved_supplier_asks_owner():
    decision = evaluate_purchase_order(po(10, 40, approved=False), CFG)
    assert decision.verdict is GateVerdict.ASK_OWNER
    assert codes(decision) == {"UNAPPROVED_SUPPLIER"}


def test_both_triggers_are_reported():
    decision = evaluate_purchase_order(po(200, 40, approved=False), CFG)
    assert decision.verdict is GateVerdict.ASK_OWNER
    assert codes(decision) == {"UNAPPROVED_SUPPLIER", "OVER_AUTO_BUDGET"}


# ---------- property tests: the safety claims ----------

_money = st.floats(min_value=0.01, max_value=10_000, allow_nan=False, allow_infinity=False)


@given(current=_money, proposed=_money, cost=_money)
def test_auto_price_change_never_breaks_margin_or_swing_limits(current, proposed, cost):
    decision = evaluate_price_action(price(current, proposed, cost), CFG)
    if decision.verdict is GateVerdict.AUTO:
        margin = (proposed - cost) / proposed * 100
        change = abs(proposed - current) / current * 100
        assert margin >= CFG.min_margin_pct - 1e-6
        assert change <= CFG.max_auto_price_swing_pct + 1e-6


@given(current=_money, proposed=_money, cost=_money)
def test_auto_clearance_never_goes_below_clearance_floor(current, proposed, cost):
    decision = evaluate_price_action(price(current, proposed, cost, clearance=True), CFG)
    if decision.verdict is GateVerdict.AUTO:
        assert proposed >= cost * CFG.clearance_min_price_pct_of_cost / 100 - 1e-6
        assert proposed <= current + 1e-6


@given(
    quantity=st.integers(min_value=1, max_value=10_000),
    unit_cost=_money,
    approved=st.booleans(),
)
def test_auto_order_is_always_approved_supplier_within_budget(quantity, unit_cost, approved):
    decision = evaluate_purchase_order(po(quantity, unit_cost, approved), CFG)
    if decision.verdict is GateVerdict.AUTO:
        assert approved
        assert quantity * unit_cost <= CFG.auto_po_budget_cap + 1e-6