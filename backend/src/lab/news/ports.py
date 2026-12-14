"""Consumer-defined ports for news collection, storage, and sentiment inference."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from lab.news.models import NormalizedNewsItem
from lab.news.sentiment import (
    SentimentClassification,
    SentimentProbabilities,
    SentimentSnapshot,
)


class NewsProvider(Protocol):
    """Port implemented by external news feed adapters."""

    @property
    def provider_name(self) -> str:
        """Stable identifier for this news provider."""
        ...

    async def fetch(self, *, crawl_time: datetime | None = None) -> Sequence[NormalizedNewsItem]:
        """Fetch and normalize current items from the upstream source."""
        ...


class NewsStore(Protocol):
    """Persistence port for normalized news items."""

    async def save_items(self, items: Sequence[NormalizedNewsItem]) -> int:
        """Persist normalized items idempotently and return newly inserted row count."""
        ...


class SentimentAnalyzer(Protocol):
    """Port implemented by sentiment inference adapters."""

    @property
    def model_version(self) -> str:
        """Pinned model identifier and revision."""
        ...

    @property
    def score_mapping_version(self) -> str:
        """Version of the label/score mapping applied to raw outputs."""
        ...

    def analyze(self, text: str) -> SentimentProbabilities:
        """Classify text into raw label probabilities."""
        ...


class SentimentStore(Protocol):
    """Persistence port for sentiment classifications and point-in-time snapshots."""

    async def list_unclassified_items(
        self,
        *,
        model_version: str,
        score_mapping_version: str,
        limit: int = 100,
    ) -> Sequence[NormalizedNewsItem]:
        """Return stored news items lacking a classification for this model/mapping."""
        ...

    async def save_classification(self, classification: SentimentClassification) -> bool:
        """Persist one classification idempotently; return True if newly inserted."""
        ...

    async def list_eligible_classifications(
        self,
        *,
        coin: str,
        as_of_time: datetime,
        window_seconds: int,
        model_version: str,
        score_mapping_version: str,
    ) -> Sequence[SentimentClassification]:
        """Return classifications eligible at as_of_time within (T - W, T]."""
        ...

    async def save_snapshot(self, snapshot: SentimentSnapshot) -> bool:
        """Persist an immutable sentiment snapshot idempotently."""
        ...
