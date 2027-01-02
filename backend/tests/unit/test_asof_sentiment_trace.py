"""Trace replay tests for recorded as-of sentiment provenance."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from lab.backtest.engine import simulate
from lab.backtest.experiments import (
    ENGINE_VERSION,
    ExperimentInput,
    dataset_hash,
    source_revision,
)
from lab.backtest.trace import TraceUnavailable, TraceUnavailableReason, trace_experiment
from lab.market.models import Candle
from lab.news import (
    AsOfSentimentSource,
    SentimentClassification,
    SentimentRecord,
    SentimentStrategy,
    build_sentiment_provenance,
    register_sentiment_strategy,
)
from lab.news.sentiment import SCORE_MAPPING_VERSION
from lab.strategy import Signal, StrategyDefinition, create_default_registry

MODEL = "fixture-model@a"
MAPPING = SCORE_MAPPING_VERSION


def _candles() -> list[Candle]:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return [
        Candle(
            "BTCUSDT",
            "1m",
            start + timedelta(minutes=index),
            Decimal(100 + index),
            Decimal(101 + index),
            Decimal(99 + index),
            Decimal(100 + index),
            Decimal("2"),
            True,
        )
        for index in range(6)
    ]


@pytest.mark.asyncio
async def test_trace_replays_recorded_sentiment_input_without_rebinding_current_model() -> None:
    candles = _candles()
    source = AsOfSentimentSource(
        records=(
            SentimentRecord(
                published_at=candles[0].open_time + timedelta(seconds=30),
                crawled_at=candles[0].open_time + timedelta(seconds=40),
                classification=SentimentClassification(
                    news_id=uuid4(),
                    label="POSITIVE",
                    confidence=0.9,
                    score=0.8,
                    model_version=MODEL,
                    score_mapping_version=MAPPING,
                    created_at=candles[0].open_time + timedelta(seconds=50),
                ),
            ),
        ),
        coin="BTCUSDT",
        window_seconds=3600,
        model_version=MODEL,
        score_mapping_version=MAPPING,
    )
    registry = create_default_registry()
    register_sentiment_strategy(registry)
    definition = StrategyDefinition(
        uuid4(),
        1,
        "sentiment",
        "Sentiment",
        "sentiment",
        {},
        registry.parameter_schema("sentiment"),
    )
    simulation = simulate(
        candles,
        SentimentStrategy(),
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        sentiment_source=source.resolve,
    )
    config = {
        "window_seconds": 3600,
        "model_version": MODEL,
        "score_mapping_version": MAPPING,
    }
    provenance = {"sentiment": build_sentiment_provenance(config, simulation.sentiment_inputs)}
    inputs = ExperimentInput(
        symbol="BTCUSDT",
        timeframe="1m",
        dataset_start=candles[0].open_time,
        dataset_end=candles[-1].open_time,
        dataset_hash=dataset_hash(candles),
        strategy_definition_id=definition.strategy_id,
        strategy_version=definition.version,
        parameters=definition.parameters,
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        seed=None,
        engine_version=ENGINE_VERSION,
        code_revision=source_revision(),
        provenance=provenance,
    )

    class Definitions:
        async def get(self, strategy_id: UUID, version: int) -> StrategyDefinition:
            if strategy_id != definition.strategy_id or version != definition.version:
                raise ValueError("not found")
            return definition

    trace = await trace_experiment(inputs, candles, Definitions(), registry)
    assert [point.signal for point in trace.points] == [
        Signal.BUY,
        Signal.BUY,
        Signal.BUY,
        Signal.BUY,
        Signal.BUY,
    ]

    missing = ExperimentInput(
        symbol=inputs.symbol,
        timeframe=inputs.timeframe,
        dataset_start=inputs.dataset_start,
        dataset_end=inputs.dataset_end,
        dataset_hash=inputs.dataset_hash,
        strategy_definition_id=inputs.strategy_definition_id,
        strategy_version=inputs.strategy_version,
        parameters=inputs.parameters,
        initial_equity=inputs.initial_equity,
        fees_bps=inputs.fees_bps,
        slippage_bps=inputs.slippage_bps,
        seed=inputs.seed,
        engine_version=inputs.engine_version,
        code_revision=inputs.code_revision,
    )
    with pytest.raises(TraceUnavailable) as unavailable:
        await trace_experiment(missing, candles, Definitions(), registry)
    assert unavailable.value.reason == TraceUnavailableReason.SENTIMENT_PROVENANCE_MISMATCH
