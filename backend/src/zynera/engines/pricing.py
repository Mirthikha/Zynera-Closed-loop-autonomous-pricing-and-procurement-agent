"""Deterministic dynamic pricing engine.

Pure math: no LLM, no I/O. Every business parameter arrives as an argument.
"""

from pydantic import BaseModel, ConfigDict, Field

from zynera.schemas.actions import PriceAction


class PricingPolicyConfig(BaseModel):
    """Owner-configurable pricing behavior (no hardcoded magic numbers)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    target_margin_pct: float = Field(ge=0, lt=100)
    demand_uplift_sensitivity: float = Field(ge=0, default=0.05)
    clearance_expiry_threshold_days: float = Field(gt=0, default=1.0)
    clearance_discount_pct: float = Field(gt=0, lt=100, default=25.0)
    critical_expiry_threshold_days: float = Field(gt=0, default=0.5)
    critical_clearance_discount_pct: float = Field(gt=0, lt=100, default=40.0)


class PricingInputs(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    sku_id: str = Field(min_length=1)
    unit_cost: float = Field(gt=0)
    current_price: float = Field(gt=0)
    weather_multiplier: float = Field(gt=0)
    days_to_expiry: float | None = Field(default=None, gt=0)


class PricingResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    action: PriceAction
    strategy: str  # "target_margin" | "demand_uplift" | "clearance" | "critical_clearance"
    rationale: str


def propose_price(inputs: PricingInputs, policy: PricingPolicyConfig) -> PricingResult:
    """Compute a proposed PriceAction deterministically from cost, demand, and expiry."""
    # 1. Perishable clearance takes priority when approaching expiry.
    if inputs.days_to_expiry is not None:
        if inputs.days_to_expiry <= policy.critical_expiry_threshold_days:
            discount = policy.critical_clearance_discount_pct / 100.0
            proposed = round(inputs.current_price * (1.0 - discount), 2)
            return PricingResult(
                action=PriceAction(
                    sku_id=inputs.sku_id,
                    current_price=inputs.current_price,
                    proposed_price=max(proposed, 0.01),
                    unit_cost=inputs.unit_cost,
                    is_clearance=True,
                ),
                strategy="critical_clearance",
                rationale=(
                    f"Critical expiry window ({inputs.days_to_expiry:.2f}d left): "
                    f"applying {policy.critical_clearance_discount_pct:g}% clearance markdown."
                ),
            )
        if inputs.days_to_expiry <= policy.clearance_expiry_threshold_days:
            discount = policy.clearance_discount_pct / 100.0
            proposed = round(inputs.current_price * (1.0 - discount), 2)
            return PricingResult(
                action=PriceAction(
                    sku_id=inputs.sku_id,
                    current_price=inputs.current_price,
                    proposed_price=max(proposed, 0.01),
                    unit_cost=inputs.unit_cost,
                    is_clearance=True,
                ),
                strategy="clearance",
                rationale=(
                    f"Approaching expiry ({inputs.days_to_expiry:.2f}d left): "
                    f"applying {policy.clearance_discount_pct:g}% clearance markdown."
                ),
            )

    # 2. Normal pricing: base price achieving target margin = cost / (1 - target_margin).
    margin_divisor = 1.0 - (policy.target_margin_pct / 100.0)
    base_price = inputs.unit_cost / margin_divisor

    if inputs.weather_multiplier > 1.0:
        uplift_factor = 1.0 + (inputs.weather_multiplier - 1.0) * policy.demand_uplift_sensitivity
        proposed = round(base_price * uplift_factor, 2)
        strategy = "demand_uplift"
        rationale = (
            f"Weather demand multiplier {inputs.weather_multiplier:.2f}x: "
            f"target {policy.target_margin_pct:g}% margin + {(uplift_factor - 1) * 100:.1f}% uplift."
        )
    else:
        proposed = round(base_price, 2)
        strategy = "target_margin"
        rationale = (
            f"Maintaining {policy.target_margin_pct:g}% target margin on unit cost {inputs.unit_cost:.2f}."
        )

    return PricingResult(
        action=PriceAction(
            sku_id=inputs.sku_id,
            current_price=inputs.current_price,
            proposed_price=max(proposed, 0.01),
            unit_cost=inputs.unit_cost,
            is_clearance=False,
        ),
        strategy=strategy,
        rationale=rationale,
    )