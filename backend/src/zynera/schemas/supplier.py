from pydantic import BaseModel, ConfigDict, Field, model_validator


class ScoreWeights(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    price: float = Field(ge=0)
    defect: float = Field(ge=0)
    on_time: float = Field(ge=0)
    speed: float = Field(ge=0)

    @model_validator(mode="after")
    def _weights_sum_to_one(self) -> "ScoreWeights":
        total = self.price + self.defect + self.on_time + self.speed
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"weights must sum to 1.0, got {total}")
        return self


class SupplierScoringConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    weights: ScoreWeights
    defect_zero_score_pct: float = Field(gt=0, le=100)
    lead_time_zero_score_days: float = Field(gt=0)


class SupplierQuote(BaseModel):
    """One supplier's offer for one SKU."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    supplier_id: str = Field(min_length=1)
    unit_price: float = Field(gt=0)
    lead_time_days: float = Field(ge=0)
    defect_rate_pct: float = Field(ge=0, le=100)
    on_time_rate_pct: float = Field(ge=0, le=100)
    available_qty: int = Field(ge=0)
    approved: bool


class ScoreBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    price: float
    defect: float
    on_time: float
    speed: float


class ScoredSupplier(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    quote: SupplierQuote
    total_score: float
    breakdown: ScoreBreakdown


class ExcludedSupplier(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    supplier_id: str
    code: str
    message: str


class SupplierRanking(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ranked: list[ScoredSupplier]
    excluded: list[ExcludedSupplier]

    @property
    def best(self) -> ScoredSupplier | None:
        return self.ranked[0] if self.ranked else None