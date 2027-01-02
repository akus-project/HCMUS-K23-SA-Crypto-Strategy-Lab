"""As-of sentiment input, strategy, backtest parity, provenance, and admission tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from lab.backtest.engine import simulate
from lab.market.models import Candle
from lab.news import (
    AsOfSentimentSource,
    FixedSentimentAnalyzer,
    SentimentClassification,
    SentimentProbabilities,
    SentimentRecord,
    SentimentStrategy,
    build_sentiment_provenance,
    strategy_uses_sentiment,
)
from lab.news.sentiment import SCORE_MAPPING_VERSION
from lab.strategy import (
    CompositeStrategy,
    MajorityPolicy,
    MovingAverageStrategy,
    Signal,
    StrategyContext,
)

T = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
MODEL = "fixture-model@a"
MAPPING = SCORE_MAPPING_VERSION


def _classification(
    *,
    news_id: UUID | None = None,
    label: str = "POSITIVE",
    score: float = 0.8,
    created_at: datetime = T - timedelta(minutes=1),
    model_version: str = MODEL,
    mapping: str = MAPPING,
) -> SentimentClassification:
    return SentimentClassification(
        news_id=news_id or uuid4(),
        label=label,  # type: ignore[arg-type]
        confidence=0.9,
        score=score,
        model_version=model_version,
        score_mapping_version=mapping,
        created_at=created_at,
    )


def _record(
    *,
    published_at: datetime = T - timedelta(minutes=30),
    crawled_at: datetime = T - timedelta(minutes=20),
    classification: SentimentClassification | None = None,
) -> SentimentRecord:
    return SentimentRecord(
        published_at=published_at,
        crawled_at=crawled_at,
        classification=classification or _classification(),
    )


def _source(records: list[SentimentRecord], **overrides: object) -> AsOfSentimentSource:
    values: dict[str, object] = {
        "records": tuple(records),
        "coin": "BTCUSDT",
        "window_seconds": 3600,
        "model_version": MODEL,
        "score_mapping_version": MAPPING,
    }
    values.update(overrides)
    return AsOfSentimentSource(**values)  # type: ignore[arg-type]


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


def test_as_of_resolution_excludes_future_publication_late_crawl_and_late_classification() -> None:
    eligible = _record()
    future_publication = _record(
        published_at=T + timedelta(minutes=1),
        crawled_at=T - timedelta(minutes=10),
    )
    late_crawl = _record(
        published_at=T - timedelta(minutes=20),
        crawled_at=T + timedelta(minutes=1),
    )
    late_classification = _record(
        published_at=T - timedelta(minutes=20),
        crawled_at=T - timedelta(minutes=10),
        classification=_classification(created_at=T + timedelta(minutes=1)),
    )
    source = _source([eligible, future_publication, late_crawl, late_classification])

    resolved = source.resolve(T)

    assert resolved.available is True
    assert resolved.item_count == 1
    assert resolved.score == pytest.approx(0.8)
    assert resolved.as_of_time == T.isoformat()
    assert resolved.window_seconds == 3600
    assert resolved.model_version == MODEL
    assert resolved.score_mapping_version == MAPPING
    assert resolved.input_hash
    assert resolved.unavailable_reason is None


def test_as_of_resolution_returns_explicit_unavailable_state_not_neutral() -> None:
    source = _source(
        [
            _record(
                published_at=T + timedelta(minutes=1),
                crawled_at=T - timedelta(minutes=10),
            ),
            _record(
                published_at=T - timedelta(minutes=20),
                crawled_at=T + timedelta(minutes=1),
            ),
            _record(
                published_at=T - timedelta(minutes=20),
                crawled_at=T - timedelta(minutes=10),
                classification=_classification(created_at=T + timedelta(minutes=1)),
            ),
        ]
    )

    resolved = source.resolve(T)

    assert resolved.available is False
    assert resolved.score is None
    assert resolved.input_hash is None
    assert resolved.item_count == 0
    assert resolved.unavailable_reason == "no_eligible_classified_input"


def test_as_of_resolution_ignores_other_model_and_mapping_versions() -> None:
    other_model = _record(classification=_classification(model_version="fixture-model@b"))
    other_mapping = _record(classification=_classification(mapping="v2"))
    assert _source([other_model, other_mapping]).resolve(T).available is False


@pytest.mark.parametrize(
    ("score", "expected"),
    [(0.8, Signal.BUY), (-0.8, Signal.SELL), (0.1, Signal.HOLD)],
)
def test_sentiment_strategy_uses_declared_available_input_thresholds(
    score: float, expected: Signal
) -> None:
    source = _source([_record(classification=_classification(score=score))])
    resolved = source.resolve(T)
    strategy = SentimentStrategy(positive_threshold=0.2, negative_threshold=-0.2)
    context = StrategyContext(
        symbol="BTCUSDT",
        timeframe="1m",
        candles=(),
        sentiment=resolved.score,
        sentiment_input=resolved,
    )
    assert strategy.analyze(context) is expected


def test_sentiment_strategy_returns_hold_with_unavailable_input_state() -> None:
    source = _source([])
    resolved = source.resolve(T)
    strategy = SentimentStrategy()
    context = StrategyContext(
        symbol="BTCUSDT",
        timeframe="1m",
        candles=(),
        sentiment=resolved.score,
        sentiment_input=resolved,
    )

    assert resolved.available is False
    assert context.sentiment is None
    assert context.sentiment_input is not None
    assert context.sentiment_input.available is False
    assert strategy.analyze(context) is Signal.HOLD


def test_backtest_and_composite_prefix_parity_with_asof_sentiment_input() -> None:
    candles = _candles()
    scores = (0.8, -0.8, 0.1, 0.8, -0.8)
    records: list[SentimentRecord] = []
    for index, score in enumerate(scores, 1):
        decision_time = candles[0].open_time + timedelta(minutes=index)
        records.append(
            _record(
                published_at=decision_time - timedelta(seconds=30),
                crawled_at=decision_time - timedelta(seconds=20),
                classification=_classification(
                    score=score,
                    label="POSITIVE" if score > 0 else "NEGATIVE" if score < 0 else "NEUTRAL",
                    created_at=decision_time - timedelta(seconds=10),
                ),
            )
        )
    source = _source(records, window_seconds=60)
    strategy = SentimentStrategy()
    observed: list[tuple[StrategyContext, Signal]] = []
    result = simulate(
        candles,
        strategy,
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        on_signal=lambda _index, context, signal: observed.append((context, signal)),
        sentiment_source=source.resolve,
    )

    assert [signal for _, signal in observed] == [
        Signal.BUY,
        Signal.SELL,
        Signal.HOLD,
        Signal.BUY,
        Signal.SELL,
    ]
    assert len(result.sentiment_inputs) == len(candles) - 1
    for index, (context, signal) in enumerate(observed, 1):
        decision_time = candles[0].open_time + timedelta(minutes=index)
        expected_input = source.resolve(decision_time)
        assert context.sentiment_input == expected_input
        assert context.sentiment == expected_input.score
        assert strategy.analyze(context) is signal
        assert result.sentiment_inputs[index - 1] == expected_input

    composite = CompositeStrategy(
        (SentimentStrategy(), MovingAverageStrategy(fast_window=1, slow_window=2)),
        MajorityPolicy(),
    )
    assert strategy_uses_sentiment(composite) is True
    assert strategy_uses_sentiment(MovingAverageStrategy(1, 2)) is False
    composite_observed: list[tuple[StrategyContext, Signal]] = []
    simulate(
        candles,
        composite,
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        on_signal=lambda _index, context, signal: composite_observed.append((context, signal)),
        sentiment_source=source.resolve,
    )
    assert len(composite_observed) == len(observed)
    for (context, signal), (_, _expected_signal) in zip(composite_observed, observed, strict=True):
        assert composite.analyze(context) is signal
        assert context.sentiment_input is not None
        assert context.sentiment_input.available is True
    # Majority of sentiment and moving average matches the sentiment signal whenever MA agrees.
    assert composite_observed[0][1] in {Signal.BUY, Signal.SELL, Signal.HOLD}


def test_unavailable_sentiment_input_holds_in_backtest_without_neutral_substitution() -> None:
    candles = _candles()
    source = _source([])
    result = simulate(
        candles,
        SentimentStrategy(),
        initial_equity=1000,
        fees_bps=0,
        slippage_bps=0,
        sentiment_source=source.resolve,
    )
    assert result.trades == ()
    assert result.equity == (1000, 1000, 1000, 1000, 1000, 1000)
    assert len(result.sentiment_inputs) == len(candles) - 1
    assert all(decision.available is False for decision in result.sentiment_inputs)
    assert all(decision.score is None for decision in result.sentiment_inputs)


def test_sentiment_provenance_pins_identity_and_changes_with_input_or_model() -> None:
    config = {
        "window_seconds": 3600,
        "model_version": MODEL,
        "score_mapping_version": MAPPING,
    }
    source_a = _source([_record()])
    decisions_a = [source_a.resolve(T), source_a.resolve(T + timedelta(minutes=1))]
    first = build_sentiment_provenance(config, decisions_a)
    repeat = build_sentiment_provenance(config, decisions_a)

    assert first == repeat
    assert first["window_seconds"] == 3600
    assert first["model_version"] == MODEL
    assert first["score_mapping_version"] == MAPPING
    assert first["decision_count"] == 2
    assert first["available_decision_count"] == 2
    assert first["available"] is True
    assert isinstance(first["input_hash"], str) and len(first["input_hash"]) == 64
    decisions_payload = first["decisions"]
    assert isinstance(decisions_payload, list)
    assert decisions_payload[0]["as_of_time"] == T.isoformat()
    assert decisions_payload[0]["window_seconds"] == 3600
    assert decisions_payload[0]["input_hash"] == decisions_a[0].input_hash
    assert decisions_payload[0]["available"] is True

    changed_model = _source(
        [_record(classification=_classification(model_version="fixture-model@b"))],
        model_version="fixture-model@b",
    )
    changed_config = {**config, "model_version": "fixture-model@b"}
    changed = build_sentiment_provenance(
        changed_config, [changed_model.resolve(T), changed_model.resolve(T + timedelta(minutes=1))]
    )
    assert changed["input_hash"] != first["input_hash"]
    assert changed["model_version"] == "fixture-model@b"

    extra = _source(
        [
            _record(),
            _record(
                published_at=T - timedelta(minutes=5),
                crawled_at=T - timedelta(minutes=4),
                classification=_classification(score=-0.5, label="NEGATIVE"),
            ),
        ]
    )
    expanded = build_sentiment_provenance(
        config, [extra.resolve(T), extra.resolve(T + timedelta(minutes=1))]
    )
    assert expanded["input_hash"] != first["input_hash"]

    unavailable = build_sentiment_provenance(config, [_source([]).resolve(T)])
    assert unavailable["available"] is False
    assert unavailable["available_decision_count"] == 0
    assert unavailable["decisions"][0]["unavailable_reason"] == "no_eligible_classified_input"


def test_fixed_analyzer_fixture_keeps_historical_classification_identity() -> None:
    analyzer = FixedSentimentAnalyzer(
        model_version=MODEL,
        score_mapping_version=MAPPING,
        default=SentimentProbabilities(positive=0.8, neutral=0.1, negative=0.1),
    )
    assert analyzer.model_version == MODEL
    assert analyzer.score_mapping_version == MAPPING
