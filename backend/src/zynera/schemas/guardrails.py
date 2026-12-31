from pydantic import BaseModel, ConfigDict, Field, model_validator


class GuardrailConfig(BaseModel):
    """Owner-set limits. No defaults on purpose: every value must come from config."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    currency: str = Field(min_length=3, max_length=3)
    min_margin_pct: float = Field(ge=0, lt=100)
    max_auto_price_swing_pct: float = Field(gt=0, le=100)
    max_price_increase_hard_cap_pct: float = Field(gt=0)
    clearance_min_price_pct_of_cost: float = Field(gt=0, le=100)
    auto_po_budget_cap: float = Field(gt=0)

    @model_validator(mode="after")
    def _hard_cap_not_below_auto_limit(self) -> "GuardrailConfig":
        if self.max_price_increase_hard_cap_pct < self.max_auto_price_swing_pct:
            raise ValueError(
                "max_price_increase_hard_cap_pct must be >= max_auto_price_swing_pct"
            )
        return self