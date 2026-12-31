from enum import Enum

from pydantic import BaseModel, ConfigDict


class RoundingMode(str, Enum):
    CEIL = "ceil"
    FLOOR = "floor"
    NEAREST = "nearest"


class QuantityEngineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    rounding: RoundingMode