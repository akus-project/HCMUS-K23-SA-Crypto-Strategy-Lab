"""Application service for isolated news collection across configured providers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from lab.news.ports import NewsProvider, NewsStore


@dataclass(frozen=True, slots=True)
class NewsCollectionResult:
    """Outcome summary for one provider run."""

    provider: str
    fetched: int
    stored: int
    error: str | None = None


class NewsCollectionService:
    """Collect normalized items from one or more providers with failure isolation."""

    def __init__(
        self,
        *,
        providers: Sequence[NewsProvider],
        store: NewsStore,
    ) -> None:
        self._providers = tuple(providers)
        self._store = store

    async def collect_once(
        self, *, crawl_time: datetime | None = None
    ) -> list[NewsCollectionResult]:
        run_time = crawl_time or datetime.now(UTC)
        results: list[NewsCollectionResult] = []
        for provider in self._providers:
            try:
                items = await provider.fetch(crawl_time=run_time)
                stored = await self._store.save_items(items)
                results.append(
                    NewsCollectionResult(
                        provider=provider.provider_name,
                        fetched=len(items),
                        stored=stored,
                    )
                )
            except Exception as error:
                results.append(
                    NewsCollectionResult(
                        provider=provider.provider_name,
                        fetched=0,
                        stored=0,
                        error=str(error) or error.__class__.__name__,
                    )
                )
        return results
