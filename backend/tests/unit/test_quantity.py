import pytest
from hypothesis import given
from hypothesis import strategies as st

from zynera.engines.quantity import QuantityInputs, calculate_optimal_order_qty
from zynera.schemas.engine_config import QuantityEngineConfig, RoundingMode

CEIL = QuantityEngineConfig(rounding=RoundingMode.CEIL)


def make_inputs(**overrides) -> QuantityInputs:
    values = dict(
        base_daily_velocity=100,
        weather_multiplier=1.3,
        region_multiplier=1.0,
        demand_horizon_days=2,
        lead_time_days=1,
        safety_stock=20,
        current_inventory=60,
        storage_capacity=500,
        shelf_life_days=5,
    )
    values.update(overrides)
    return QuantityInputs(**values)


def test_demand_is_the_binding_constraint():
    result = calculate_optimal_order_qty(make_inputs(), CEIL)
    assert result.order_qty == 350
    assert result.binding_constraint == "demand"


def test_storage_limits_the_order():
    # free space = 400 - 60 = 340, below the 350 demand need
    result = calculate_optimal_order_qty(make_inputs(storage_capacity=400), CEIL)
    assert result.order_qty == 340
    assert result.binding_constraint == "storage"


def test_shelf_life_limits_the_order():
    # sellable before expiry = 130 * 1.5 - 60 = 135
    result = calculate_optimal_order_qty(make_inputs(shelf_life_days=1.5), CEIL)
    assert result.order_qty == 135
    assert result.binding_constraint == "shelf_life"


def test_overstocked_orders_nothing():
    result = calculate_optimal_order_qty(
        make_inputs(current_inventory=500, storage_capacity=600), CEIL
    )
    assert result.order_qty == 0
    assert result.binding_constraint == "none"


def test_non_perishable_has_no_shelf_life_cap():
    result = calculate_optimal_order_qty(make_inputs(shelf_life_days=None), CEIL)
    assert result.shelf_life_cap is None
    assert result.order_qty == 350


@pytest.mark.parametrize(
    ("mode", "expected"),
    [(RoundingMode.CEIL, 34), (RoundingMode.FLOOR, 33), (RoundingMode.NEAREST, 33)],
)
def test_rounding_modes(mode, expected):
    inputs = make_inputs(
        base_daily_velocity=33.3,
        weather_multiplier=1.0,
        demand_horizon_days=1,
        lead_time_days=0,
        safety_stock=0,
        current_inventory=0,
        storage_capacity=1000,
        shelf_life_days=None,
    )
    result = calculate_optimal_order_qty(inputs, QuantityEngineConfig(rounding=mode))
    assert result.order_qty == expected


_non_negative = st.floats(min_value=0, max_value=10_000, allow_nan=False, allow_infinity=False)
_multiplier = st.floats(min_value=0.1, max_value=5, allow_nan=False, allow_infinity=False)
_shelf_life = st.one_of(
    st.none(),
    st.floats(min_value=0.1, max_value=60, allow_nan=False, allow_infinity=False),
)


@given(
    velocity=_non_negative,
    weather=_multiplier,
    region=_multiplier,
    horizon=_non_negative,
    lead=_non_negative,
    safety=_non_negative,
    inventory=_non_negative,
    capacity=_non_negative,
    shelf_life=_shelf_life,
    mode=st.sampled_from(list(RoundingMode)),
)
def test_order_never_exceeds_any_cap(
    velocity, weather, region, horizon, lead, safety, inventory, capacity, shelf_life, mode
):
    inputs = QuantityInputs(
        base_daily_velocity=velocity,
        weather_multiplier=weather,
        region_multiplier=region,
        demand_horizon_days=horizon,
        lead_time_days=lead,
        safety_stock=safety,
        current_inventory=inventory,
        storage_capacity=capacity,
        shelf_life_days=shelf_life,
    )
    result = calculate_optimal_order_qty(inputs, QuantityEngineConfig(rounding=mode))

    assert result.order_qty >= 0
    assert result.order_qty <= result.storage_cap + 1e-6
    if result.shelf_life_cap is not None:
        assert result.order_qty <= result.shelf_life_cap + 1e-6