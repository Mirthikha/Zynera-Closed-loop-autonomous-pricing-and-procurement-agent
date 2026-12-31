import pytest
from pydantic import ValidationError

from zynera.config_loader import load_config
from zynera.schemas.engine_config import QuantityEngineConfig
from zynera.schemas.guardrails import GuardrailConfig

VALID_GUARDRAILS = (
    "currency: INR\n"
    "min_margin_pct: 10\n"
    "max_auto_price_swing_pct: 5\n"
    "max_price_increase_hard_cap_pct: 20\n"
    "clearance_min_price_pct_of_cost: 60\n"
    "auto_po_budget_cap: 5000\n"
)


def test_default_guardrails_load():
    config = load_config("guardrails.default.yaml", GuardrailConfig)
    assert 0 <= config.min_margin_pct < 100
    assert config.max_price_increase_hard_cap_pct >= config.max_auto_price_swing_pct


def test_default_quantity_config_loads():
    config = load_config("quantity_engine.default.yaml", QuantityEngineConfig)
    assert config.rounding.value in {"ceil", "floor", "nearest"}


def test_missing_file_fails_loudly(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_config("nope.yaml", GuardrailConfig, config_dir=tmp_path)


def test_valid_inline_config_loads(tmp_path):
    (tmp_path / "g.yaml").write_text(VALID_GUARDRAILS)
    assert load_config("g.yaml", GuardrailConfig, config_dir=tmp_path).currency == "INR"


def test_unknown_key_is_rejected(tmp_path):
    (tmp_path / "g.yaml").write_text(VALID_GUARDRAILS + "surprise: 1\n")
    with pytest.raises(ValidationError):
        load_config("g.yaml", GuardrailConfig, config_dir=tmp_path)


def test_missing_key_is_rejected(tmp_path):
    (tmp_path / "g.yaml").write_text("currency: INR\n")
    with pytest.raises(ValidationError):
        load_config("g.yaml", GuardrailConfig, config_dir=tmp_path)


def test_hard_cap_below_auto_limit_is_rejected(tmp_path):
    (tmp_path / "g.yaml").write_text(
        VALID_GUARDRAILS.replace("max_price_increase_hard_cap_pct: 20", "max_price_increase_hard_cap_pct: 3")
    )
    with pytest.raises(ValidationError):
        load_config("g.yaml", GuardrailConfig, config_dir=tmp_path)


from zynera.schemas.catalog import (
    ProductsConfig,
    ScenarioConfig,
    StoreConfig,
    SuppliersConfig,
)


def test_store_products_suppliers_load():
    store = load_config("store.grocery.yaml", StoreConfig)
    products = load_config("products.grocery.yaml", ProductsConfig)
    suppliers = load_config("suppliers.grocery.yaml", SuppliersConfig)
    assert store.currency == "INR"
    assert len(products.products) >= 3
    assert any(not s.approved for s in suppliers.suppliers)


@pytest.mark.parametrize(
    "scenario_file",
    [
        "scenarios/heatwave.yaml",
        "scenarios/cost_spike.yaml",
        "scenarios/expiry_evening.yaml",
    ],
)
def test_scenarios_load(scenario_file):
    scenario = load_config(scenario_file, ScenarioConfig)
    assert scenario.total_ticks >= 1
    assert len(scenario.shocks) >= 1