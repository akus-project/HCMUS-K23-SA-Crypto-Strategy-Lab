"""Pure sentiment-threshold strategy, as-of input source, and registry helper."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite

from lab.news.models import require_utc
from lab.news.sentiment import (
    SentimentClassification,
    SentimentRecord,
    build_sentiment_snapshot,
)
from lab.strategy.composite import CompositeStrategy
from lab.strategy.domain import SentimentInput, Signal, Strategy, StrategyContext
from lab.strategy.registry import StrategyRegistry


@dataclass(frozen=True, slots=True)
class SentimentStrategy:
    """Pure sentiment-threshold strategy reading declared sentiment input."""

    positive_threshold: float = 0.2
    negative_threshold: float = -0.2

    def __post_init__(self) -> None:
        for name, value in (
            ("positive_threshold", self.positive_threshold),
            ("negative_threshold", self.negative_threshold),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or value < -1.0
                or value > 1.0
            ):
                raise ValueError(f"{name} must be a finite number in [-1, 1]")
        if self.negative_threshold >= self.positive_threshold:
            raise ValueError("negative_threshold must be less than positive_threshold")

    def analyze(self, context: StrategyContext) -> Signal:
        declared = context.sentiment_input
        sentiment: float | None
        if declared is not None:
            if not declared.available or declared.score is None:
                return Signal.HOLD
            sentiment = declared.score
        else:
            sentiment = context.sentiment
        if sentiment is None or isinstance(sentiment, bool) or not isfinite(sentiment):
            return Signal.HOLD
        if sentiment > self.positive_threshold:
            return Signal.BUY
        if sentiment < self.negative_threshold:
            return Signal.SELL
        return Signal.HOLD


@dataclass(frozen=True, slots=True)
class AsOfSentimentSource:
    """Resolve immutable point-in-time sentiment inputs from stored records."""

    records: tuple[SentimentRecord, ...]
    coin: str
    window_seconds: int
    model_version: str
    score_mapping_version: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "records", tuple(self.records))
        if not self.coin.strip():
            raise ValueError("coin is required")
        if type(self.window_seconds) is not int or self.window_seconds < 1:
            raise ValueError("window_seconds must be a positive integer")
        if not self.model_version or not self.score_mapping_version:
            raise ValueError("model_version and score_mapping_version are required")

    def resolve(self, as_of_time: datetime) -> SentimentInput:
        as_of_utc = require_utc(as_of_time, field_name="as_of_time")
        window_start = as_of_utc - timedelta(seconds=self.window_seconds)
        eligible: list[SentimentClassification] = []
        for record in self.records:
            classification = record.classification
            if (
                classification.model_version != self.model_version
                or classification.score_mapping_version != self.score_mapping_version
            ):
                continue
            published = require_utc(record.published_at, field_name="published_at")
            crawled = require_utc(record.crawled_at, field_name="crawled_at")
            classified = require_utc(classification.created_at, field_name="created_at")
            if not (window_start < published <= as_of_utc):
                continue
            if crawled > as_of_utc or classified > as_of_utc:
                continue
            eligible.append(classification)
        eligible.sort(
            key=lambda item: (
                str(item.news_id),
                item.model_version,
                item.score_mapping_version,
            )
        )
        as_of_iso = as_of_utc.isoformat()
        if not eligible:
            return SentimentInput(
                available=False,
                score=None,
                as_of_time=as_of_iso,
                window_seconds=self.window_seconds,
                model_version=self.model_version,
                score_mapping_version=self.score_mapping_version,
                input_hash=None,
                item_count=0,
                unavailable_reason="no_eligible_classified_input",
            )
        snapshot = build_sentiment_snapshot(
            coin=self.coin,
            as_of_time=as_of_utc,
            window_seconds=self.window_seconds,
            model_version=self.model_version,
            score_mapping_version=self.score_mapping_version,
            classifications=eligible,
            created_at=as_of_utc,
        )
        return SentimentInput(
            available=True,
            score=snapshot.score,
            as_of_time=as_of_iso,
            window_seconds=self.window_seconds,
            model_version=self.model_version,
            score_mapping_version=self.score_mapping_version,
            input_hash=snapshot.input_hash,
            item_count=snapshot.item_count,
            unavailable_reason=None,
        )


def strategy_uses_sentiment(strategy: Strategy) -> bool:
    """Return whether a resolved strategy or any composite child needs sentiment."""
    if isinstance(strategy, SentimentStrategy):
        return True
    if isinstance(strategy, CompositeStrategy):
        return any(strategy_uses_sentiment(child) for child in strategy.strategies)
    return False


def build_sentiment_provenance(
    config: Mapping[str, object],
    decisions: Sequence[SentimentInput],
) -> dict[str, object]:
    """Freeze decision times, window, input hashes, versions and availability."""
    try:
        window_seconds = config["window_seconds"]
        model_version = config["model_version"]
        score_mapping_version = config["score_mapping_version"]
    except KeyError as error:
        raise ValueError(f"sentiment config is missing {error.args[0]}") from error
    if type(window_seconds) is not int or window_seconds < 1:
        raise ValueError("sentiment window_seconds must be a positive integer")
    if not isinstance(model_version, str) or not model_version:
        raise ValueError("sentiment model_version is required")
    if not isinstance(score_mapping_version, str) or not score_mapping_version:
        raise ValueError("sentiment score_mapping_version is required")
    digest = hashlib.sha256()
    for decision in decisions:
        if decision.window_seconds is not None and decision.window_seconds != window_seconds:
            raise ValueError("sentiment decision window does not match provenance config")
        if decision.model_version is not None and decision.model_version != model_version:
            raise ValueError("sentiment decision model does not match provenance config")
        if (
            decision.score_mapping_version is not None
            and decision.score_mapping_version != score_mapping_version
        ):
            raise ValueError("sentiment decision mapping does not match provenance config")
        digest.update((decision.as_of_time or "").encode("utf-8"))
        digest.update(b"|")
        digest.update(b"1" if decision.available else b"0")
        digest.update(b"|")
        digest.update((decision.input_hash or "").encode("utf-8"))
        digest.update(b"\n")
    decision_payload = [decision.to_dict() for decision in decisions]
    return {
        "window_seconds": window_seconds,
        "model_version": model_version,
        "score_mapping_version": score_mapping_version,
        "decision_count": len(decisions),
        "available_decision_count": sum(1 for decision in decisions if decision.available),
        "available": bool(decisions) and all(decision.available for decision in decisions),
        "input_hash": digest.hexdigest(),
        "decisions": decision_payload,
    }


def _sentiment_factory(parameters: Mapping[str, object]) -> Strategy:
    allowed = {"positive_threshold", "negative_threshold"}
    unknown = parameters.keys() - allowed
    if unknown:
        raise ValueError(f"unknown strategy parameters: {', '.join(sorted(unknown))}")
    pos = parameters.get("positive_threshold", 0.2)
    neg = parameters.get("negative_threshold", -0.2)
    if isinstance(pos, bool) or not isinstance(pos, (int, float)):
        raise ValueError("positive_threshold must be a finite number")
    if isinstance(neg, bool) or not isinstance(neg, (int, float)):
        raise ValueError("negative_threshold must be a finite number")
    return SentimentStrategy(float(pos), float(neg))


def register_sentiment_strategy(registry: StrategyRegistry) -> None:
    """Register the sentiment strategy on a StrategyRegistry without modifying lab.strategy."""
    registry.register(
        "sentiment",
        _sentiment_factory,
        {
            "type": "object",
            "properties": {
                "positive_threshold": {"type": "number", "minimum": -1.0, "maximum": 1.0},
                "negative_threshold": {"type": "number", "minimum": -1.0, "maximum": 1.0},
            },
        },
    )
