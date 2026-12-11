"""Validated search inputs and durable queue identifiers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, FiniteFloat, StrictInt

from lab.search.bounds import SearchLimits


class StrategyReference(BaseModel):
    strategy_definition_id: UUID
    strategy_version: StrictInt = Field(ge=1, le=2**31 - 1)


class SearchRequest(BaseModel):
    symbol: str
    timeframe: str
    start: datetime
    end: datetime
    strategies: list[StrategyReference] = Field(min_length=2)
    initial_equity: FiniteFloat = Field(gt=0)
    fees_bps: FiniteFloat = Field(ge=0)
    slippage_bps: FiniteFloat = Field(ge=0, lt=10_000)
    seed: StrictInt = Field(ge=-(2**31), le=2**31 - 1)
    max_candidates: StrictInt | None = Field(default=None, ge=1, le=2**31 - 1)
    max_duration_seconds: FiniteFloat | None = Field(default=None, gt=0)
    max_no_improvement: StrictInt | None = Field(default=None, ge=1, le=2**31 - 1)

    def limits(self) -> SearchLimits:
        return SearchLimits(self.max_candidates, self.max_duration_seconds, self.max_no_improvement)


@dataclass(frozen=True, slots=True)
class Job:
    id: UUID
    run_id: UUID
    kind: str
    ordinal: int
    token: UUID
