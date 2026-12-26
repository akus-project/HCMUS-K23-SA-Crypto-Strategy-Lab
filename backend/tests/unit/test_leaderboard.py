from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from lab.backtest.evaluation import Metrics


def entry(
    *,
    experiment_id: object | None = None,
    symbol: str = "BTCUSDT",
    timeframe: str = "1m",
    started: int = 1,
    total_return: float = 0.1,
    win_rate: float = 0.5,
    drawdown: float = 0.1,
    profit_factor: float | None = 2.0,
    sharpe: float | None = 1.0,
) -> object:
    from lab.leaderboard.models import LeaderboardEntry

    return LeaderboardEntry(
        experiment_id=experiment_id or uuid4(),
        symbol=symbol,
        timeframe=timeframe,
        dataset_start=datetime(2026, 1, 1, tzinfo=UTC),
        dataset_end=datetime(2026, 1, 2, tzinfo=UTC),
        dataset_hash=f"dataset-{started}",
        strategy_definition_id=uuid4(),
        strategy_version=1,
        parameters={"period": 2},
        completed_at=datetime(2026, 1, 1, 0, started, tzinfo=UTC),
        metrics=Metrics(total_return, 10, win_rate, drawdown, 3, profit_factor, sharpe),
    )


def test_leaderboard_context_score_ties_sort_nulls_and_top_k() -> None:
    from lab.leaderboard.ranking import rank_entries

    first = entry(started=1)
    tied_later = entry(started=2)
    higher_return = entry(started=3, total_return=0.2)
    invalid = entry(started=4, profit_factor=None)
    different_context = entry(started=5, symbol="ETHUSDT")
    rows = rank_entries([tied_later, higher_return, invalid, first, different_context])
    assert [row.experiment_id for row in rows] == [
        higher_return.experiment_id,
        first.experiment_id,
        tied_later.experiment_id,
        different_context.experiment_id,
    ]
    assert rows[0].score > rows[1].score
    sorted_rows = rank_entries([tied_later, higher_return, first], sort_by="total_return")
    assert [row.experiment_id for row in sorted_rows] == [
        higher_return.experiment_id,
        first.experiment_id,
        tied_later.experiment_id,
    ]
    assert len(rank_entries([tied_later, higher_return, first], limit=2)) == 2


def test_leaderboard_ties_use_return_drawdown_then_completion() -> None:
    from lab.leaderboard.ranking import rank_entries

    # Keep the documented score equal while exercising secondary keys.
    high_return = entry(started=3, total_return=0.12, drawdown=0.1, win_rate=0.475)
    low_drawdown = entry(started=2, total_return=0.1, drawdown=0.05, win_rate=0.35)
    earlier = entry(started=1, total_return=0.1, drawdown=0.1, win_rate=0.5)
    assert rank_entries([earlier, low_drawdown, high_return])[0].score == pytest.approx(
        rank_entries([earlier, low_drawdown, high_return])[-1].score
    )
    assert [item.experiment_id for item in rank_entries([earlier, low_drawdown, high_return])] == [
        high_return.experiment_id,
        low_drawdown.experiment_id,
        earlier.experiment_id,
    ]


def test_score_formula_can_recompute_existing_metrics_without_backtest() -> None:
    from lab.leaderboard.ranking import LeaderboardScore, score_metrics

    metrics = entry().metrics
    first = score_metrics(metrics)
    second = score_metrics(
        metrics,
        formula=LeaderboardScore(return_weight=1, win_weight=0, risk_weight=0),
    )
    assert first != second
    assert second == pytest.approx(55)


def test_documented_score_is_sixty_six_and_final_ties_use_stable_id() -> None:
    from lab.leaderboard.ranking import rank_entries, score_metrics

    first_id, second_id = UUID(int=1), UUID(int=2)
    first = entry(
        experiment_id=first_id,
        started=1,
        total_return=0.2,
        win_rate=0.6,
        drawdown=0.1,
    )
    second = entry(
        experiment_id=second_id,
        started=1,
        total_return=0.2,
        win_rate=0.6,
        drawdown=0.1,
    )

    assert score_metrics(first.metrics) == pytest.approx(66)
    assert [row.experiment_id for row in rank_entries([second, first])] == [first_id, second_id]


def test_leaderboard_excludes_malformed_required_metrics() -> None:
    from lab.leaderboard.ranking import rank_entries

    malformed = entry()
    malformed = replace(malformed, metrics=replace(malformed.metrics, total_return="invalid"))
    assert rank_entries([malformed]) == []


def test_leaderboard_excludes_invalid_trade_counts() -> None:
    from lab.leaderboard.ranking import rank_entries

    negative = entry()
    negative = replace(negative, metrics=replace(negative.metrics, trade_count=-1))
    fractional = entry(started=2)
    fractional = replace(fractional, metrics=replace(fractional.metrics, trade_count=1.5))
    assert rank_entries([negative, fractional]) == []


def test_leaderboard_sorts_metrics_isolates_dataset_ranges_and_excludes_nulls() -> None:
    from lab.leaderboard.ranking import rank_entries

    low_drawdown = entry(started=1, total_return=0.1, win_rate=0.4, drawdown=0.02, sharpe=1.2)
    high_win = entry(started=2, total_return=0.2, win_rate=0.8, drawdown=0.25, sharpe=0.9)
    high_sharpe = entry(started=3, total_return=0.15, win_rate=0.6, drawdown=0.10, sharpe=2.5)
    null_sharpe = entry(started=4, total_return=0.9, win_rate=0.9, drawdown=0.01, sharpe=None)
    zero_trade = replace(
        entry(started=5),
        metrics=Metrics(0.0, 0.0, 0.0, 0.0, 0, None, None),
    )
    different_range = replace(
        entry(started=6, total_return=0.5),
        dataset_end=datetime(2026, 1, 3, tzinfo=UTC),
    )
    pool = [low_drawdown, high_win, high_sharpe, null_sharpe, zero_trade, different_range]
    top_per_range = rank_entries(pool, sort_by="max_drawdown", limit=1)
    assert [item.experiment_id for item in top_per_range] == [
        low_drawdown.experiment_id,
        different_range.experiment_id,
    ]
    same_range = [
        item
        for item in rank_entries(pool, sort_by="max_drawdown")
        if item.dataset_end == datetime(2026, 1, 2, tzinfo=UTC)
    ]
    assert [item.experiment_id for item in same_range] == [
        low_drawdown.experiment_id,
        high_sharpe.experiment_id,
        high_win.experiment_id,
    ]
    assert [
        item.experiment_id
        for item in rank_entries(
            [low_drawdown, high_win, high_sharpe, null_sharpe, zero_trade],
            sort_by="max_drawdown",
            descending=True,
        )
    ] == [high_win.experiment_id, high_sharpe.experiment_id, low_drawdown.experiment_id]
    assert [
        item.experiment_id
        for item in rank_entries(
            [low_drawdown, high_win, high_sharpe, null_sharpe], sort_by="win_rate"
        )
    ] == [high_win.experiment_id, high_sharpe.experiment_id, low_drawdown.experiment_id]
    assert [
        item.experiment_id
        for item in rank_entries(
            [low_drawdown, high_win, high_sharpe, zero_trade], sort_by="sharpe_ratio"
        )
    ] == [high_sharpe.experiment_id, low_drawdown.experiment_id, high_win.experiment_id]
