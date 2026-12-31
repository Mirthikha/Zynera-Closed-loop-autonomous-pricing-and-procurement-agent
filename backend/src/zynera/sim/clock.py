"""Simulation clock: tracks current tick and total horizon."""

from pydantic import BaseModel, ConfigDict, Field


class SimClock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tick: int = Field(default=0, ge=0)
    total_ticks: int = Field(gt=0)

    @property
    def is_finished(self) -> bool:
        return self.tick >= self.total_ticks

    def advance(self) -> int:
        self.tick += 1
        return self.tick