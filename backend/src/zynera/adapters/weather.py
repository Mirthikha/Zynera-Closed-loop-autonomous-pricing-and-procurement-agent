"""Live weather adapter using Open-Meteo (free, no API key) with offline fallback."""

import json
import urllib.request

from pydantic import BaseModel, ConfigDict

from zynera.schemas.catalog import ScenarioConfig


class WeatherSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tick: int
    condition: str
    multiplier: float
    temperature_c: float | None = None
    source: str = "scenario"  # "open-meteo" | "scenario"


def _multiplier_from_temperature(temp_c: float) -> tuple[str, float]:
    if temp_c >= 35:
        return "hot", 1.45
    if temp_c >= 30:
        return "warm", 1.20
    if temp_c >= 20:
        return "pleasant", 1.00
    return "cool", 0.90


def fetch_live_weather(
    latitude: float,
    longitude: float,
    timeout_sec: float = 3.0,
) -> tuple[float, str, float] | None:
    """Return (temp_c, condition, multiplier) from Open-Meteo, or None if unavailable."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={latitude}&longitude={longitude}&current=temperature_2m"
    )
    try:
        with urllib.request.urlopen(url, timeout=timeout_sec) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        temp_c = float(payload["current"]["temperature_2m"])
        condition, mult = _multiplier_from_temperature(temp_c)
        return temp_c, condition, mult
    except Exception:
        return None


def get_weather_snapshot(
    scenario: ScenarioConfig,
    tick: int,
    effective_multipliers: dict[str, float],
    latitude: float | None = None,
    longitude: float | None = None,
) -> WeatherSnapshot:
    if latitude is not None and longitude is not None:
        live = fetch_live_weather(latitude, longitude)
        if live is not None:
            temp_c, condition, mult = live
            return WeatherSnapshot(
                tick=tick,
                condition=condition,
                multiplier=round(mult, 2),
                temperature_c=round(temp_c, 1),
                source="open-meteo",
            )

    peak_mult = (
        max(effective_multipliers.values())
        if effective_multipliers
        else scenario.base_weather_multiplier
    )
    return WeatherSnapshot(
        tick=tick,
        condition=scenario.weather_condition,
        multiplier=round(peak_mult, 2),
        source="scenario",
    )