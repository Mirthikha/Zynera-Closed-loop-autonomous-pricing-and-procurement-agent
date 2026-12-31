from pydantic import BaseModel, ConfigDict, Field


class StoreConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    store_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    currency: str = Field(min_length=3, max_length=3)
    region_multiplier: float = Field(gt=0)
    starting_cash: float = Field(ge=0)
    demand_horizon_days: float = Field(gt=0)
    default_safety_stock: float = Field(ge=0)
    target_margin_pct: float = Field(ge=0, lt=100)
    latitude: float = Field(default=11.0168, ge=-90, le=90)
    longitude: float = Field(default=76.9558, ge=-180, le=180)


class ProductConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    sku_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    unit_cost: float = Field(gt=0)
    current_price: float = Field(gt=0)
    base_daily_velocity: float = Field(ge=0)
    current_inventory: int = Field(ge=0)
    storage_capacity: int = Field(gt=0)
    safety_stock: float = Field(ge=0)
    shelf_life_days: float | None = Field(default=None, gt=0)
    days_to_expiry: float | None = Field(default=None, gt=0)
    mrp: float | None = Field(default=None, gt=0)


class ProductsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    products: list[ProductConfig] = Field(min_length=1)
    


class SupplierSkuOffer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    sku_id: str = Field(min_length=1)
    unit_price: float = Field(gt=0)
    available_qty: int = Field(ge=0)


class SupplierRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    supplier_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    lead_time_days: float = Field(ge=0)
    defect_rate_pct: float = Field(ge=0, le=100)
    on_time_rate_pct: float = Field(ge=0, le=100)
    approved: bool
    offers: list[SupplierSkuOffer] = Field(min_length=1)


class SuppliersConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    suppliers: list[SupplierRecord] = Field(min_length=1)


class ScenarioShock(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tick: int = Field(ge=1)
    sku_ids: list[str] = Field(default_factory=list)
    weather_multiplier: float | None = Field(default=None, gt=0)
    cost_multiplier: float | None = Field(default=None, gt=0)
    days_to_expiry_override: float | None = Field(default=None, gt=0)
    label: str = Field(min_length=1)


class ScenarioConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    scenario_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    total_ticks: int = Field(ge=1)
    weather_condition: str = Field(min_length=1)
    base_weather_multiplier: float = Field(gt=0)
    shocks: list[ScenarioShock] = Field(default_factory=list)