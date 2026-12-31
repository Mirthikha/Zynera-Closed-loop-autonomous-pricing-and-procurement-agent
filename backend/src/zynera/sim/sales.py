"""Deterministic sales simulator."""

import math

from pydantic import BaseModel, ConfigDict, Field


class SaleResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    sku_id: str
    demand_units: int = Field(ge=0)
    sold_units: int = Field(ge=0)
    stockout_units: int = Field(ge=0)
    revenue: float = Field(ge=0)
    cogs: float = Field(ge=0)


def simulate_sku_sale(
    sku_id: str,
    base_daily_velocity: float,
    weather_multiplier: float,
    region_multiplier: float,
    current_inventory: int,
    unit_price: float,
    unit_cost: float,
) -> SaleResult:
    """Compute one tick of sales, stockouts, revenue, and COGS for a SKU."""
    demand = max(0, math.floor(base_daily_velocity * weather_multiplier * region_multiplier + 0.5))
    sold = min(demand, current_inventory)
    stockout = max(0, demand - current_inventory)

    return SaleResult(
        sku_id=sku_id,
        demand_units=demand,
        sold_units=sold,
        stockout_units=stockout,
        revenue=round(sold * unit_price, 2),
        cogs=round(sold * unit_cost, 2),
    )