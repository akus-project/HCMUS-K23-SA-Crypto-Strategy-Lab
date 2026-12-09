"""Pure score, eligibility, tie-breaking, and metric sorting rules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from math import isfinite
from typing import Literal

from lab.backtest.evaluation import Metrics
from lab.leaderboard.models import LeaderboardEntry

SortMetric = Literal["score", "total_return", "win_rate", "max_drawdown", "sharpe_ratio"]


@dataclass(frozen=True, slots=True)
class LeaderboardScore:
    return_weight: float = 0.5
    win_weight: float = 0.2
    risk_weight: float = 0.3

    def __post_init__(self) -> None:
        values = (self.return_weight, self.win_weight, self.risk_weight)
        if any(not isfinite(value) or value < 0 for value in values):
            raise ValueError("score weights must be finite and nonnegative")
        if sum(values) == 0:
            raise ValueError("at least one score weight must be positive")


DEFAULT_SCORE = LeaderboardScore()


def score_metrics(metrics: Metrics, *, formula: LeaderboardScore = DEFAULT_SCORE) -> float:
    if metrics.profit_factor is None or metrics.sharpe_ratio is None:
        raise ValueError("null required metrics are not leaderboard-eligible")
    return float(
        Decimal(100)
        * (
            _clamp_decimal((Decimal(str(metrics.total_return)) * 100 + 100) / 200)
            * Decimal(str(formula.return_weight))
            + _clamp_decimal(Decimal(str(metrics.win_rate))) * Decimal(str(formula.win_weight))
            + (1 - _clamp_decimal(Decimal(str(metrics.max_drawdown)) * 100 / 50))
            * Decimal(str(formula.risk_weight))
        )
        / sum(
            Decimal(str(weight))
            for weight in (formula.return_weight, formula.win_weight, formula.risk_weight)
        )
    )


def rank_entries(
    entries: list[LeaderboardEntry],
    *,
    sort_by: SortMetric = "score",
    descending: bool | None = None,
    limit: int | None = None,
    formula: LeaderboardScore = DEFAULT_SCORE,
) -> list[LeaderboardEntry]:
    if sort_by not in {"score", "total_return", "win_rate", "max_drawdown", "sharpe_ratio"}:
        raise ValueError(f"unsupported leaderboard sort metric: {sort_by}")
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("leaderboard limit must be a positive integer")
    eligible: list[LeaderboardEntry] = []
    for entry in entries:
        if not _valid_metrics(entry.metrics):
            continue
        score = score_metrics(entry.metrics, formula=formula)
        eligible.append(
            LeaderboardEntry(
                entry.experiment_id,
                entry.symbol,
                entry.timeframe,
                entry.dataset_start,
                entry.dataset_end,
                entry.dataset_hash,
                entry.strategy_definition_id,
                entry.strategy_version,
                entry.parameters,
                entry.completed_at,
                entry.metrics,
                score,
            )
        )
    groups: dict[tuple[str, str, datetime, datetime], list[LeaderboardEntry]] = {}
    for entry in eligible:
        context_key = (entry.symbol, entry.timeframe, entry.dataset_start, entry.dataset_end)
        groups.setdefault(context_key, []).append(entry)
    result: list[LeaderboardEntry] = []
    for context_key in sorted(groups):
        group = groups[context_key]
        group.sort(
            key=lambda item: (
                -item.score,
                -item.metrics.total_return,
                item.metrics.max_drawdown,
                item.completed_at,
                str(item.experiment_id),
            )
        )
        if sort_by != "score":
            reverse = descending if descending is not None else sort_by != "max_drawdown"
            group.sort(
                key=lambda item: getattr(item.metrics, sort_by),
                reverse=reverse,
            )
        result.extend(group[:limit] if limit is not None else group)
    return result


def _valid_metrics(metrics: Metrics) -> bool:
    if type(metrics.trade_count) is not int or metrics.trade_count < 0:
        return False
    values = (
        metrics.total_return,
        metrics.net_pnl,
        metrics.win_rate,
        metrics.max_drawdown,
        metrics.profit_factor,
        metrics.sharpe_ratio,
    )
    return all(
        isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)
        for value in values
    )


def _clamp_decimal(value: Decimal) -> Decimal:
    return min(Decimal(1), max(Decimal(0), value))
