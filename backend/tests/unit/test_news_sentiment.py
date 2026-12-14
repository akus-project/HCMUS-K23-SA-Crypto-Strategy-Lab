"""Unit tests for sentiment score mapping, snapshots, and provenance."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from lab.news.sentiment import (
    FINBERT_MODEL_VERSION,
    SCORE_MAPPING_VERSION,
    SentimentClassification,
    SentimentProbabilities,
    build_sentiment_snapshot,
    compute_snapshot_input_hash,
    map_probabilities_v1,
)


def test_map_probabilities_v1_separates_confidence_and_signed_score() -> None:
    label, confidence, score = map_probabilities_v1(
        SentimentProbabilities(positive=0.1, neutral=0.1, negative=0.8)
    )
    assert label == "NEGATIVE"
    assert confidence == pytest.approx(0.8)
    assert score == pytest.approx(-0.7)


def test_map_probabilities_v1_neutral_returns_zero_signed_score() -> None:
    label, confidence, score = map_probabilities_v1(
        SentimentProbabilities(positive=0.25, neutral=0.65, negative=0.10)
    )
    assert label == "NEUTRAL"
    assert confidence == pytest.approx(0.65)
    assert score == 0.0


def test_build_sentiment_snapshot_empty_window() -> None:
    as_of = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    snapshot = build_sentiment_snapshot(
        coin="BTCUSDT",
        as_of_time=as_of,
        window_seconds=3600,
        model_version=FINBERT_MODEL_VERSION,
        score_mapping_version=SCORE_MAPPING_VERSION,
        classifications=[],
        created_at=as_of,
    )
    assert snapshot.item_count == 0
    assert snapshot.label == "NEUTRAL"
    assert snapshot.score == 0.0
    assert snapshot.distribution.positive_count == 0
    assert snapshot.distribution.neutral_count == 0
    assert snapshot.distribution.negative_count == 0
    assert snapshot.distribution.positive_pct == 0.0
    assert snapshot.distribution.neutral_pct == 0.0
    assert snapshot.distribution.negative_pct == 0.0


def test_build_sentiment_snapshot_distribution_sums_to_100() -> None:
    now = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    items = (
        [
            SentimentClassification(
                news_id=uuid4(),
                label="POSITIVE",
                confidence=0.9,
                score=0.8,
                model_version=FINBERT_MODEL_VERSION,
                score_mapping_version=SCORE_MAPPING_VERSION,
                created_at=now,
            )
            for _ in range(5)
        ]
        + [
            SentimentClassification(
                news_id=uuid4(),
                label="NEUTRAL",
                confidence=0.7,
                score=0.0,
                model_version=FINBERT_MODEL_VERSION,
                score_mapping_version=SCORE_MAPPING_VERSION,
                created_at=now,
            )
            for _ in range(3)
        ]
        + [
            SentimentClassification(
                news_id=uuid4(),
                label="NEGATIVE",
                confidence=0.8,
                score=-0.5,
                model_version=FINBERT_MODEL_VERSION,
                score_mapping_version=SCORE_MAPPING_VERSION,
                created_at=now,
            )
            for _ in range(2)
        ]
    )

    snapshot = build_sentiment_snapshot(
        coin="BTCUSDT",
        as_of_time=now,
        window_seconds=3600,
        model_version=FINBERT_MODEL_VERSION,
        score_mapping_version=SCORE_MAPPING_VERSION,
        classifications=items,
        created_at=now,
    )
    assert snapshot.item_count == 10
    assert snapshot.label == "POSITIVE"
    assert snapshot.score == pytest.approx(0.3)
    assert snapshot.distribution.positive_count == 5
    assert snapshot.distribution.neutral_count == 3
    assert snapshot.distribution.negative_count == 2
    assert (
        snapshot.distribution.positive_pct
        + snapshot.distribution.neutral_pct
        + snapshot.distribution.negative_pct
    ) == pytest.approx(100.0)


def test_snapshot_input_hash_is_order_independent_and_deterministic() -> None:
    id_a, id_b = uuid4(), uuid4()
    h1 = compute_snapshot_input_hash(
        [(id_a, FINBERT_MODEL_VERSION, "v1"), (id_b, FINBERT_MODEL_VERSION, "v1")]
    )
    h2 = compute_snapshot_input_hash(
        [(id_b, FINBERT_MODEL_VERSION, "v1"), (id_a, FINBERT_MODEL_VERSION, "v1")]
    )
    h3 = compute_snapshot_input_hash(
        [(id_a, FINBERT_MODEL_VERSION, "v2"), (id_b, FINBERT_MODEL_VERSION, "v1")]
    )
    assert h1 == h2
    assert h1 != h3
