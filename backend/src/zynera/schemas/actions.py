from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class GateVerdict(str, Enum):
    AUTO = "auto"
    ASK_OWNER = "ask_owner"
    BLOCK = "block"


class PriceAction(BaseModel):
    """A price change an agent wants to make."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    sku_id: str = Field(min_length=1)
    current_price: float = Field(gt=0)
    proposed_price: float = Field(gt=0)
    unit_cost: float = Field(gt=0)          # the locked wholesale cost
    is_clearance: bool = False              # expiry markdown, not a normal repricing
    mrp: float | None = Field(default=None, gt=0)  # legal ceiling (e.g. India MRP)


class PurchaseOrderAction(BaseModel):
    """A purchase order an agent wants to place."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    sku_id: str = Field(min_length=1)
    supplier_id: str = Field(min_length=1)
    quantity: int = Field(gt=0)
    unit_cost: float = Field(gt=0)
    supplier_approved: bool                 # False = new or unvetted supplier


class GateReason(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str
    verdict: GateVerdict
    message: str


class GateDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    verdict: GateVerdict
    reasons: list[GateReason]