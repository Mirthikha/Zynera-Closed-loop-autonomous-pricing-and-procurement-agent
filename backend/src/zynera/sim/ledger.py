"""Financial & inventory ledger for the simulation."""

from pydantic import BaseModel, ConfigDict, Field


class TickSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tick: int
    revenue: float
    cogs: float
    profit: float
    stockouts: int
    ending_cash: float
    total_inventory: int
    events: list[str]


class Ledger(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cash: float
    total_revenue: float = Field(default=0.0, ge=0)
    total_cogs: float = Field(default=0.0, ge=0)
    total_po_spend: float = Field(default=0.0, ge=0)
    total_stockouts: int = Field(default=0, ge=0)
    history: list[TickSummary] = Field(default_factory=list)

    @property
    def total_profit(self) -> float:
        return round(self.total_revenue - self.total_cogs, 2)

    def record_tick(
        self,
        tick: int,
        revenue: float,
        cogs: float,
        stockouts: int,
        po_spend: float,
        total_inventory: int,
        events: list[str],
    ) -> TickSummary:
        self.total_revenue = round(self.total_revenue + revenue, 2)
        self.total_cogs = round(self.total_cogs + cogs, 2)
        self.total_po_spend = round(self.total_po_spend + po_spend, 2)
        self.total_stockouts += stockouts
        self.cash = round(self.cash + revenue - po_spend, 2)

        summary = TickSummary(
            tick=tick,
            revenue=round(revenue, 2),
            cogs=round(cogs, 2),
            profit=round(revenue - cogs, 2),
            stockouts=stockouts,
            ending_cash=self.cash,
            total_inventory=total_inventory,
            events=events,
        )
        self.history.append(summary)
        return summary