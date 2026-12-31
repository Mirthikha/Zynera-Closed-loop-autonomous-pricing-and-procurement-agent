"""Scenario shock resolver: applies YAML-configured shocks for each tick."""

from pydantic import BaseModel, ConfigDict

from zynera.schemas.catalog import ScenarioConfig


class ActiveShockState(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    weather_multiplier_by_sku: dict[str, float]
    cost_multiplier_by_sku: dict[str, float]
    expiry_override_by_sku: dict[str, float]
    events: list[str]


def resolve_shocks_for_tick(
    scenario: ScenarioConfig,
    tick: int,
    sku_ids: list[str],
) -> ActiveShockState:
    """Resolve cumulative weather/cost multipliers and expiry overrides up to `tick`."""
    weather_mult = {sku: scenario.base_weather_multiplier for sku in sku_ids}
    cost_mult = {sku: 1.0 for sku in sku_ids}
    expiry_override: dict[str, float] = {}
    events: list[str] = []

    for shock in scenario.shocks:
        if shock.tick > tick:
            continue
        targets = shock.sku_ids if shock.sku_ids else sku_ids
        if shock.tick == tick:
            events.append(shock.label)
        for sku in targets:
            if sku not in weather_mult:
                continue
            if shock.weather_multiplier is not None:
                weather_mult[sku] = shock.weather_multiplier
            if shock.cost_multiplier is not None:
                cost_mult[sku] = shock.cost_multiplier
            if shock.days_to_expiry_override is not None:
                expiry_override[sku] = shock.days_to_expiry_override

    return ActiveShockState(
        weather_multiplier_by_sku=weather_mult,
        cost_multiplier_by_sku=cost_mult,
        expiry_override_by_sku=expiry_override,
        events=events,
    )