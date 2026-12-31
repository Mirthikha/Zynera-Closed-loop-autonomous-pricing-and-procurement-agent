"""Deterministic reorder-quantity engine.

Pure math: no LLM, no I/O. Every business value arrives as an argument.
"""

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from zynera.schemas.engine_config import QuantityEngineConfig, RoundingMode

# Numerical hygiene only: stops float noise like 350.00000000000006 rounding up to 351.
_FLOAT_DECIMALS = 9

Binding = Literal["demand", "storage", "shelf_life", "none"]


class QuantityInputs(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    base_daily_velocity: float = Field(ge=0)      # units sold per day, normal conditions
    weather_multiplier: float = Field(gt=0)
    region_multiplier: float = Field(gt=0)
    demand_horizon_days: float = Field(ge=0)      # days of cover wanted after delivery
    lead_time_days: float = Field(ge=0)           # supplier delivery time
    safety_stock: float = Field(ge=0)
    current_inventory: float = Field(ge=0)
    storage_capacity: float = Field(ge=0)         # TOTAL physical capacity in units
    shelf_life_days: float | None = Field(default=None, gt=0)  # None = does not expire


class QuantityResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    order_qty: int = Field(ge=0)
    raw_need: float                  # demand-based need before any cap (can be negative)
    storage_cap: float               # free space available for new units
    shelf_life_cap: float | None     # units sellable before expiry, None if non-perishable
    binding_constraint: Binding      # which limit decided the final number


def _round(value: float, mode: RoundingMode) -> int:
    value = round(value, _FLOAT_DECIMALS)
    if mode is RoundingMode.CEIL:
        return math.ceil(value)
    if mode is RoundingMode.FLOOR:
        return math.floor(value)
    return math.floor(value + 0.5)


def calculate_optimal_order_qty(
    inputs: QuantityInputs, config: QuantityEngineConfig
) -> QuantityResult:
    adjusted_velocity = (
        inputs.base_daily_velocity * inputs.weather_multiplier * inputs.region_multiplier
    )
    cover_days = inputs.demand_horizon_days + inputs.lead_time_days
    raw_need = adjusted_velocity * cover_days + inputs.safety_stock - inputs.current_inventory

    caps: dict[str, float] = {
        "storage": max(inputs.storage_capacity - inputs.current_inventory, 0.0),
    }
    if inputs.shelf_life_days is not None:
        caps["shelf_life"] = max(
            adjusted_velocity * inputs.shelf_life_days - inputs.current_inventory, 0.0
        )

    if raw_need <= 0:
        return QuantityResult(
            order_qty=0,
            raw_need=raw_need,
            storage_cap=caps["storage"],
            shelf_life_cap=caps.get("shelf_life"),
            binding_constraint="none",
        )

    tightest_name, tightest_cap = min(caps.items(), key=lambda item: item[1])
    if tightest_cap < raw_need:
        binding: Binding = tightest_name  # type: ignore[assignment]
        target = tightest_cap
    else:
        binding = "demand"
        target = raw_need

    quantity = _round(target, config.rounding)
    # Rounding up must never push the order past a physical or expiry limit.
    quantity = min(quantity, math.floor(round(tightest_cap, _FLOAT_DECIMALS)))
    quantity = max(quantity, 0)

    return QuantityResult(
        order_qty=quantity,
        raw_need=raw_need,
        storage_cap=caps["storage"],
        shelf_life_cap=caps.get("shelf_life"),
        binding_constraint=binding,
    )