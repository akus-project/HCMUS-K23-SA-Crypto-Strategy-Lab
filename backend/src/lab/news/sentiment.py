"""Domain models, score mapping, snapshots, and provenance for sentiment analysis."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from lab.news.models import require_utc

FINBERT_COMMIT = "4556d13015211d73dccd3fdd39d39232506f3e43"
FINBERT_MODEL_VERSION = f"ProsusAI/finbert@{FINBERT_COMMIT}"
SCORE_MAPPING_VERSION = "v1"

SentimentLabel = Literal["POSITIVE", "NEUTRAL", "NEGATIVE"]


@dataclass(frozen=True, slots=True)
class SentimentProbabilities:
    """Raw label probabilities emitted by a SentimentAnalyzer."""

    positive: float
    neutral: float
    negative: float

    def __post_init__(self) -> None:
        for name, value in (
            ("positive", self.positive),
            ("neutral", self.neutral),
            ("negative", self.negative),
        ):
            if value < 0.0 or value > 1.0:
                raise ValueError(f"{name} probability must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class SentimentClassification:
    """Persisted classification for one news item under a pinned model/mapping."""

    news_id: UUID
    label: SentimentLabel
    confidence: float
    score: float
    model_version: str
    score_mapping_version: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SentimentRecord:
    """One classification paired with its article's publication and crawl times."""

    published_at: datetime
    crawled_at: datetime
    classification: SentimentClassification


@dataclass(frozen=True, slots=True)
class SentimentDistribution:
    """Counts and percentages of classified items in a window."""

    positive_count: int
    neutral_count: int
    negative_count: int
    positive_pct: float
    neutral_pct: float
    negative_pct: float


@dataclass(frozen=True, slots=True)
class SentimentSnapshot:
    """Point-in-time aggregated sentiment snapshot with provenance."""

    coin: str
    as_of_time: datetime
    window_seconds: int
    model_version: str
    score_mapping_version: str
    item_count: int
    score: float
    label: SentimentLabel
    distribution: SentimentDistribution
    input_hash: str
    created_at: datetime


def map_probabilities_v1(
    probs: SentimentProbabilities,
) -> tuple[SentimentLabel, float, float]:
    """Map probabilities to (label, confidence, signed_score) using mapping v1."""
    candidates: tuple[tuple[SentimentLabel, float], ...] = (
        ("POSITIVE", probs.positive),
        ("NEUTRAL", probs.neutral),
        ("NEGATIVE", probs.negative),
    )
    label, confidence = max(candidates, key=lambda pair: pair[1])
    if label == "NEUTRAL":
        return label, confidence, 0.0
    signed_score = max(-1.0, min(1.0, probs.positive - probs.negative))
    return label, confidence, signed_score


def compute_snapshot_input_hash(entries: Sequence[tuple[UUID, str, str]]) -> str:
    """Compute deterministic SHA-256 over sorted (news_id, model_version, mapping_version)."""
    digest = hashlib.sha256()
    for news_id, model_version, mapping_version in sorted(
        (str(item_id), model_ver, map_ver) for item_id, model_ver, map_ver in entries
    ):
        digest.update(f"{news_id}|{model_version}|{mapping_version}\n".encode())
    return digest.hexdigest()


def build_sentiment_snapshot(
    *,
    coin: str,
    as_of_time: datetime,
    window_seconds: int,
    model_version: str,
    score_mapping_version: str,
    classifications: Sequence[SentimentClassification],
    created_at: datetime,
) -> SentimentSnapshot:
    """Aggregate eligible classifications into a point-in-time snapshot."""
    if window_seconds <= 0:
        raise ValueError("window_seconds must be positive")
    as_of_utc = require_utc(as_of_time, field_name="as_of_time")
    created_utc = require_utc(created_at, field_name="created_at")

    input_hash = compute_snapshot_input_hash(
        [(item.news_id, item.model_version, item.score_mapping_version) for item in classifications]
    )
    total = len(classifications)
    if total == 0:
        return SentimentSnapshot(
            coin=coin,
            as_of_time=as_of_utc,
            window_seconds=window_seconds,
            model_version=model_version,
            score_mapping_version=score_mapping_version,
            item_count=0,
            score=0.0,
            label="NEUTRAL",
            distribution=SentimentDistribution(
                positive_count=0,
                neutral_count=0,
                negative_count=0,
                positive_pct=0.0,
                neutral_pct=0.0,
                negative_pct=0.0,
            ),
            input_hash=input_hash,
            created_at=created_utc,
        )

    pos = sum(1 for item in classifications if item.label == "POSITIVE")
    neu = sum(1 for item in classifications if item.label == "NEUTRAL")
    neg = sum(1 for item in classifications if item.label == "NEGATIVE")
    mean_score = sum(item.score for item in classifications) / total
    if mean_score > 0.0:
        label: SentimentLabel = "POSITIVE"
    elif mean_score < 0.0:
        label = "NEGATIVE"
    else:
        label = "NEUTRAL"

    return SentimentSnapshot(
        coin=coin,
        as_of_time=as_of_utc,
        window_seconds=window_seconds,
        model_version=model_version,
        score_mapping_version=score_mapping_version,
        item_count=total,
        score=mean_score,
        label=label,
        distribution=SentimentDistribution(
            positive_count=pos,
            neutral_count=neu,
            negative_count=neg,
            positive_pct=(pos * 100.0) / total,
            neutral_pct=(neu * 100.0) / total,
            negative_pct=(neg * 100.0) / total,
        ),
        input_hash=input_hash,
        created_at=created_utc,
    )
