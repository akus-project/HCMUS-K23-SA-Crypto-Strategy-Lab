"""Unit tests for sentiment score mapping, snapshots, and provenance."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest

from lab.news import (
    FINBERT_MODEL_VERSION,
    GEMINI_SENTIMENT_MODEL,
    SCORE_MAPPING_VERSION,
    FixedSentimentAnalyzer,
    GeminiSentimentAnalyzer,
    NormalizedNewsItem,
    SentimentClassification,
    SentimentProbabilities,
    SentimentService,
    SentimentSnapshot,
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


class InMemorySentimentStore:
    def __init__(self, items: Sequence[NormalizedNewsItem]) -> None:
        self.items = list(items)
        self.classifications: dict[tuple[UUID, str, str], SentimentClassification] = {}
        self.snapshots: list[SentimentSnapshot] = []

    async def list_unclassified_items(
        self,
        *,
        model_version: str,
        score_mapping_version: str,
        limit: int = 100,
    ) -> Sequence[NormalizedNewsItem]:
        return [
            item
            for item in self.items
            if (item.id, model_version, score_mapping_version) not in self.classifications
        ][:limit]

    async def save_classification(self, classification: SentimentClassification) -> bool:
        key = (
            classification.news_id,
            classification.model_version,
            classification.score_mapping_version,
        )
        if key in self.classifications:
            return False
        self.classifications[key] = classification
        return True

    async def list_eligible_classifications(
        self,
        *,
        coin: str,
        as_of_time: datetime,
        window_seconds: int,
        model_version: str,
        score_mapping_version: str,
    ) -> Sequence[SentimentClassification]:
        window_start = as_of_time - timedelta(seconds=window_seconds)
        eligible: list[SentimentClassification] = []
        for item in self.items:
            if coin not in item.related_coins:
                continue
            if not (
                window_start < item.published_at <= as_of_time and item.crawl_time <= as_of_time
            ):
                continue
            key = (item.id, model_version, score_mapping_version)
            if key in self.classifications:
                eligible.append(self.classifications[key])
        return eligible

    async def save_snapshot(self, snapshot: SentimentSnapshot) -> bool:
        self.snapshots.append(snapshot)
        return True


@pytest.mark.asyncio
async def test_sentiment_service_isolates_model_failure_and_computes_snapshot() -> None:
    t0 = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
    good_item = NormalizedNewsItem(
        id=uuid4(),
        source="SEC Press Releases",
        url="https://www.sec.gov/1",
        title="Bitcoin ETF approval",
        content="BTC inflow",
        published_at=datetime(2026, 12, 14, 9, 30, tzinfo=UTC),
        crawl_time=datetime(2026, 12, 14, 9, 35, tzinfo=UTC),
        related_coins=("BTCUSDT",),
    )
    failing_item = NormalizedNewsItem(
        id=uuid4(),
        source="SEC Press Releases",
        url="https://www.sec.gov/2",
        title="Broken item",
        content="triggers failure",
        published_at=datetime(2026, 12, 14, 9, 40, tzinfo=UTC),
        crawl_time=datetime(2026, 12, 14, 9, 45, tzinfo=UTC),
        related_coins=("BTCUSDT",),
    )

    def handler(text: str) -> SentimentProbabilities:
        if "Broken item" in text:
            raise RuntimeError("inference failed")
        return SentimentProbabilities(positive=0.85, neutral=0.10, negative=0.05)

    store = InMemorySentimentStore([good_item, failing_item])
    service = SentimentService(analyzer=FixedSentimentAnalyzer(handler=handler), store=store)

    batch = await service.classify_pending(now=t0)
    assert batch.attempted == 2
    assert batch.classified == 1
    assert batch.failed == 1
    assert batch.errors == ("inference failed",)

    snapshot = await service.compute_as_of_snapshot(coin="BTCUSDT", as_of_time=t0, now=t0)
    assert snapshot.item_count == 1
    assert snapshot.label == "POSITIVE"
    assert snapshot.score == pytest.approx(0.8)
    assert len(store.snapshots) == 1


def test_gemini_sentiment_analyzer_parses_and_normalizes_response() -> None:
    captured_headers: dict[str, str] = {}
    captured_url: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_url.append(str(request.url))
        captured_headers.update(dict(request.headers))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": '{"positive": 0.7, "neutral": 0.2, "negative": 0.1}'}
                            ]
                        }
                    }
                ]
            },
            request=request,
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        analyzer = GeminiSentimentAnalyzer(api_key="test-key", client=client)
        probs = analyzer.analyze("Bitcoin ETF inflows surge")

    assert analyzer.model_version == GEMINI_SENTIMENT_MODEL
    assert analyzer.score_mapping_version == SCORE_MAPPING_VERSION
    assert captured_url == [
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_SENTIMENT_MODEL}:generateContent"
    ]
    assert captured_headers.get("x-goog-api-key") == "test-key"
    assert probs.positive == pytest.approx(0.7)
    assert probs.neutral == pytest.approx(0.2)
    assert probs.negative == pytest.approx(0.1)


def test_gemini_sentiment_analyzer_requires_nonempty_api_key() -> None:
    with pytest.raises(ValueError, match="api_key"):
        GeminiSentimentAnalyzer(api_key="   ")
