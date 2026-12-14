"""Consumer-defined ports for news collection and storage."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from lab.news.models import NormalizedNewsItem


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
