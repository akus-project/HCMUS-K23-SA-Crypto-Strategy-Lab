"""Immutable leaderboard entry values."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from lab.backtest.evaluation import Metrics


@dataclass(frozen=True, slots=True)
class LeaderboardEntry:
    experiment_id: UUID
    symbol: str
    timeframe: str
    dataset_start: datetime
    dataset_end: datetime
    dataset_hash: str
    strategy_definition_id: UUID
    strategy_version: int
    parameters: dict[str, object]
    completed_at: datetime
    metrics: Metrics
    score: float = 0.0
